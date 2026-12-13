"""AnturiAPIn käynnistys ja yhteinen virheiden käsittely."""

# Käynnistyksessä luetaan CORS-asetus ympäristöstä. Lokin avulla ylläpitäjä
# saa tietokantavirheen syyn, vaikka asiakkaalle lähetetään vain yleinen viesti.
import logging
import os
import sqlite3
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

import database
from models import Virhe
# Kukin moduuli kokoaa yhden aihealueen reitit. Pelkkä import ei vielä liitä niitä sovellukseen.
from routers import anturit, mittaukset, tilat


# Uvicorn etsii komennolla main:app tästä tiedostosta app-olion. FastAPI ajaa tämän
# käynnistysfunktion ennen ensimmäistä pyyntöä.
@asynccontextmanager
async def lifespan(app: FastAPI):
    database.alusta()
    # Ennen yield-kohtaa luodaan puuttuvat taulut. Suoritus jatkuu tästä sammutettaessa. Pysyvää
    # tietokantayhteyttä ei tarvitse sulkea, koska jokainen pyyntö sulkee omansa.
    yield


# FastAPI voi hylätä pyynnön jo ennen reittifunktion suoritusta. Tämä käsittelijä muotoilee myös
# nuo virheet yhtenäiseksi JSON-vastaukseksi.
async def syotevirhe(request: Request, virhe: RequestValidationError):
    # Palauta kenttä ja selite, älä koko virheellistä syötettä.
    tiedot = []
    for kohta in virhe.errors():
        # loc kertoo virheen sijainnin. Esimerkiksi ('body', 'lampotila') muuttuu luettavaksi
        # tekstiksi body.lampotila.
        kentta = ".".join(str(osa) for osa in kohta["loc"])
        tiedot.append(f"{kentta}: {kohta['msg']}")
    return JSONResponse(status_code=422, content={"detail": " | ".join(tiedot)})


# Yhteys on tässä vaiheessa jo purkanut epäonnistuneen transaktion. Tekninen syy tallentuu
# palvelimen lokiin, asiakkaalle riittää yleinen kuvaus.
async def tietokantavirhe(request: Request, virhe: sqlite3.DatabaseError):
    logging.exception("Tietokantavirhe")
    # Esimerkiksi lukittu tietokanta voi vapautua myöhemmin. Muut tietokantavirheet käsitellään
    # palvelimen sisäisinä virheinä.
    if isinstance(virhe, sqlite3.OperationalError):
        return JSONResponse(status_code=503, content={"detail": "Tietokanta ei ole käytettävissä."})
    return JSONResponse(status_code=500, content={"detail": "Tietokantatoiminto epäonnistui."})


def sallitut_originit() -> list[str]:
    """Lue pilkuin erotellut selaimen lähtöosoitteet käynnistyksessä."""
    originit = []
    for arvo in os.getenv("ANTURIAPI_CORS_ORIGINS", "").split(","):
        origin = arvo.strip()
        if not origin:
            continue
        # Origin sisältää protokollan, palvelimen ja mahdollisen portin.
        # Virheellinen asetus pysäyttää käynnistyksen. Erityisesti tähti
        # avaisi Starletten CORS-tarkistuksen kaikille lähtöosoitteille.
        osat = urlsplit(origin)
        if (
            osat.scheme not in ("http", "https")
            or not osat.hostname
            or osat.username is not None
            or origin != f"{osat.scheme}://{osat.netloc}"
            or "*" in origin
            or not origin.isascii()
            or any(merkki.isspace() for merkki in origin)
        ):
            raise ValueError("Tarkista ANTURIAPI_CORS_ORIGINS. Anna vain HTTP(S)-origineja.")
        # urlsplit tarkistaa portin numeron ja sallitun välin vasta sitä luettaessa.
        if osat.port == 0 or osat.netloc.endswith(":"):
            raise ValueError("Tarkista CORS-originin portti.")
        originit.append(origin)
    return originit


def luo_sovellus() -> FastAPI:
    """Rakenna Uvicornille tai testille oma sovellus nykyisillä asetuksilla."""
    # responses kertoo Swaggerille virhevastauksen rakenteen. Varsinainen HTTP-vastaus syntyy
    # reitissä tai yhteisessä virheenkäsittelijässä.
    app = FastAPI(
        title="AnturiAPI",
        description=(
            "Tehdashallin lämpötilat ja anturien tilahistoria. Lisää ensin anturi "
            "POST /anturit -pyynnöllä. Käytä sen tunnusta seuraavissa pyynnöissä. "
            "Anna ajat aikavyöhykkeineen, esimerkiksi 2026-12-13T10:00:00Z."
        ),
        lifespan=lifespan,
        responses={
            404: {"model": Virhe, "description": "Anturia tai mittausta ei löytynyt."},
            422: {"model": Virhe, "description": "Virheellinen syöte."},
            500: {"model": Virhe, "description": "Tietokantatoiminto epäonnistui."},
            503: {"model": Virhe, "description": "Tietokanta ei ole käytettävissä."},
        },
    )
    # Rekisteröinti yhdistää HTTP-metodin ja polun Python-funktioon. Esimerkiksi POST
    # /anturit/32/mittaukset päätyy mittaukset.lisaa_mittaus-funktioon.
    app.include_router(anturit.router)
    app.include_router(mittaukset.router)
    app.include_router(tilat.router)
    # FastAPI välittää käsittelijöille pyynnön ja nostetun poikkeuksen.
    app.add_exception_handler(RequestValidationError, syotevirhe)
    app.add_exception_handler(sqlite3.DatabaseError, tietokantavirhe)

    # Selaimen OPTIONS-esikyselyn hoitaa väliohjelmisto. Listaan kuuluvat
    # ainoastaan varsinaiset API-metodit. Swagger käyttää samaa originia.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=sallitut_originit(),
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Content-Type"],
        allow_credentials=False,
    )
    return app


# Uvicornin main:app ja test_api.py käyttävät tätä valmista oliota.
app = luo_sovellus()
