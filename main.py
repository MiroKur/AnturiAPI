"""AnturiAPIn käynnistys ja yhteinen virheiden käsittely."""

import logging
import sqlite3
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

import database
from models import Virhe
from routers import anturit, mittaukset, tilat


@asynccontextmanager
async def lifespan(app: FastAPI):
    database.alusta()
    yield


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
app.include_router(anturit.router)
app.include_router(mittaukset.router)
app.include_router(tilat.router)


@app.exception_handler(RequestValidationError)
async def syotevirhe(request: Request, virhe: RequestValidationError):
    # Palauta kenttä ja selite, älä koko virheellistä syötettä.
    tiedot = []
    for kohta in virhe.errors():
        kentta = ".".join(str(osa) for osa in kohta["loc"])
        tiedot.append(f"{kentta}: {kohta['msg']}")
    return JSONResponse(status_code=422, content={"detail": " | ".join(tiedot)})


@app.exception_handler(sqlite3.DatabaseError)
async def tietokantavirhe(request: Request, virhe: sqlite3.DatabaseError):
    logging.exception("Tietokantavirhe")
    if isinstance(virhe, sqlite3.OperationalError):
        return JSONResponse(status_code=503, content={"detail": "Tietokanta ei ole käytettävissä."})
    return JSONResponse(status_code=500, content={"detail": "Tietokantatoiminto epäonnistui."})
