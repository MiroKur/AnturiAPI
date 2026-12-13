"""AnturiAPIn käynnistys ja yhteinen virheiden käsittely."""

# Käynnistyksessä luetaan CORS-asetus ympäristöstä. Lokin avulla ylläpitäjä
# saa tietokantavirheen syyn, vaikka asiakkaalle lähetetään vain yleinen viesti.
import asyncio
import logging
import sqlite3
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DBAPIError, SQLAlchemyError

import database
from config import sallitut_originit

# Kukin moduuli kokoaa yhden aihealueen reitit. Pelkkä import ei vielä liitä niitä sovellukseen.
from routers import anturit, lohkot, mittaukset, tilat
from schemas import Virhe
from services.valvonta import valvo


# Uvicorn etsii komennolla main:app tästä tiedostosta app-olion. FastAPI ajaa tämän
# käynnistysfunktion ennen ensimmäistä pyyntöä.
@asynccontextmanager
async def lifespan(app: FastAPI):
    engine = database.luo_engine(database.TIETOKANTA)
    try:
        database.alusta(engine)
        # Starlette kopioi tämän sanakirjan kunkin pyynnön state-olioon.
        # database.istunto käyttää engineä uuden Sessionin avaamiseen.
        tehtava = asyncio.create_task(valvo(engine), name="anturivalvonta")
        try:
            yield {"engine": engine, "valvonta": tehtava}
        finally:
            # Peru lapsi ja odota myös käynnissä oleva säietyö ennen disposea.
            # Vain itse pyydetty lapsen peruutus on normaali lopputulos.
            tehtava.cancel()
            try:
                await tehtava
            except asyncio.CancelledError:
                if asyncio.current_task().cancelling():
                    raise
    finally:
        engine.dispose()


# FastAPI voi hylätä pyynnön jo ennen reittifunktion suoritusta. Tämä käsittelijä muotoilee myös
# nuo virheet yhtenäiseksi JSON-vastaukseksi.
async def syotevirhe(request: Request, virhe: RequestValidationError):
    # Muotoillaan tutut kentät suomeksi. Tuntemattoman kentän nimikin on
    # käyttäjän syötettä, joten sitä tai syötettyä arvoa ei toisteta.
    ohjeet = {
        "id": "Anna positiivinen kokonaislukutunnus.",
        "anturi_id": "Anna positiivinen anturitunnus kokonaislukuna.",
        "mittaus_id": "Anna positiivinen mittaustunnus kokonaislukuna.",
        "tunniste": "Anna 1–32 merkin lohkotunniste (A–Z, a–z, 0–9, _ tai -).",
        "ensimmainen_anturi": "Anna ensimmäinen anturi ja sen id.",
        "lohko": "Käytä 1–32 merkkiä joukosta A–Z, a–z, 0–9, _ ja -.",
        "tila": "Sallitut tilat ovat normaali, virhe, huolto ja pois_kaytosta.",
        "lampotila": "Anna lämpötila lukuna enintään yhdellä desimaalilla. Alaraja on −273,1 °C.",
        "alku": "Anna aikavyöhykkeellinen aika, esim. 2026-03-01T10:00:00Z.",
        "loppu": "Anna aikavyöhykkeellinen aika, esim. 2026-03-01T12:00:00Z.",
    }
    tiedot = []
    for kohta in virhe.errors():
        # loc on esimerkiksi ('body', 'lampotila'). Sen viimeinen osa
        # kertoo, minkä kentän ohje auttaa korjaamaan pyynnön.
        sijainti = kohta["loc"]
        kentta = sijainti[-1] if sijainti else None
        if kohta["type"] == "extra_forbidden":
            tiedot.append("JSON sisältää ylimääräisen kentän.")
        elif kentta == "tila" and request.url.path.endswith("/virheet"):
            tiedot.append("Anturin oma ilmoitus sallii vain tilan virhe.")
        elif kentta in ohjeet:
            tiedot.append(f"{kentta}: {ohjeet[kentta]}")
        else:
            tiedot.append("Tarkista pyynnön JSON-rakenne ja pakolliset kentät.")
    return JSONResponse(status_code=422, content={"detail": " | ".join(tiedot)})


# Yhteys on tässä vaiheessa jo purkanut epäonnistuneen transaktion. Tekninen syy tallentuu
# palvelimen lokiin, asiakkaalle riittää yleinen kuvaus.
async def tietokantavirhe(request: Request, virhe: SQLAlchemyError):
    logging.getLogger(__name__).exception("Tietokantavirhe")
    # Esimerkiksi lukittu tietokanta voi vapautua myöhemmin. Muut tietokantavirheet käsitellään
    # palvelimen sisäisinä virheinä.
    # Myös esimerkiksi väärä SQL-lause on OperationalError. Sen SQLITE_ERROR
    # on ohjelmavirhe (500). Yhteyden tai lukon ongelmaa voi yrittää myöhemmin.
    # SQLAlchemy käärii tietokanta-ajurin poikkeuksen orig-kenttään.
    syy = virhe.orig if isinstance(virhe, DBAPIError) else virhe
    koodi = getattr(syy, "sqlite_errorname", "")
    if isinstance(syy, sqlite3.OperationalError) and (
        not koodi or koodi.startswith(("SQLITE_BUSY", "SQLITE_LOCKED", "SQLITE_CANTOPEN"))
    ):
        return JSONResponse(status_code=503, content={"detail": "Tietokanta ei ole käytettävissä."})
    return JSONResponse(status_code=500, content={"detail": "Tietokantatoiminto epäonnistui."})


async def sisainen_virhe(request: Request, virhe: Exception):
    """Pidä myös odottamattoman virheen vastaus JSONina. Palvelin lokittaa syyn."""
    return JSONResponse(status_code=500, content={"detail": "Palvelimen sisäinen virhe."})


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
            422: {"model": Virhe, "description": "Virheellinen syöte."},
            500: {"model": Virhe, "description": "Palvelimen sisäinen virhe."},
            503: {"model": Virhe, "description": "Tietokanta ei ole käytettävissä."},
        },
    )
    # Rekisteröinti yhdistää HTTP-metodin ja polun Python-funktioon. Esimerkiksi POST
    # /anturit/32/mittaukset päätyy mittaukset.lisaa_mittaus-funktioon.
    app.include_router(anturit.router)
    app.include_router(lohkot.router)
    app.include_router(mittaukset.router)
    app.include_router(tilat.router)
    # FastAPI välittää käsittelijöille pyynnön ja nostetun poikkeuksen.
    app.add_exception_handler(RequestValidationError, syotevirhe)
    app.add_exception_handler(SQLAlchemyError, tietokantavirhe)
    app.add_exception_handler(Exception, sisainen_virhe)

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
