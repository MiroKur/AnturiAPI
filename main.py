"""AnturiAPIn käynnistys ja yhteinen virheiden käsittely."""

import logging
import sqlite3
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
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


# responses kertoo Swaggerille virhevastauksen rakenteen. Varsinainen HTTP-vastaus syntyy
# reitissä tai alla olevassa virheenkäsittelijässä.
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


# FastAPI voi hylätä pyynnön jo ennen reittifunktion suoritusta. Tämä käsittelijä muotoilee myös
# nuo virheet yhtenäiseksi JSON-vastaukseksi.
@app.exception_handler(RequestValidationError)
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
@app.exception_handler(sqlite3.DatabaseError)
async def tietokantavirhe(request: Request, virhe: sqlite3.DatabaseError):
    logging.exception("Tietokantavirhe")
    # Esimerkiksi lukittu tietokanta voi vapautua myöhemmin. Muut tietokantavirheet käsitellään
    # palvelimen sisäisinä virheinä.
    if isinstance(virhe, sqlite3.OperationalError):
        return JSONResponse(status_code=503, content={"detail": "Tietokanta ei ole käytettävissä."})
    return JSONResponse(status_code=500, content={"detail": "Tietokantatoiminto epäonnistui."})
