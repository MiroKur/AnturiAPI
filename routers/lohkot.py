"""Lohkonäkymät. main.py rekisteröi reitit samaan sovellukseen kuin anturit."""

from fastapi import APIRouter, HTTPException
from sqlmodel import select

import schemas
from database import Istunto
from models import Anturi, Lohko, Mittaus
from rajaus import vain_parametrit
from services.lohkot import rekisteroi

router = APIRouter(prefix="/lohkot", tags=["Lohkot"], dependencies=[vain_parametrit()])


@router.get(
    "/{tunniste}/anturit",
    response_model=list[schemas.LohkonAnturi],
    summary="Hae lohkon anturit ja niiden uusimmat mittaukset",
)
def lohkon_anturit(tunniste: schemas.Lohko, db: Istunto):
    """Jos anturilla ei ole mittauksia, viimeisin_mittaus on null. Tyhjä tulos on []."""
    # correlate sitoo alikyselyn ulomman haun anturiin. LIMIT 1 antaa
    # yhtä anturia kohti vain yhden mittaustunnuksen, myös tasatilanteessa.
    uusin = (
        select(Mittaus.id)
        .where(Mittaus.anturi_id == Anturi.id)
        .order_by(Mittaus.aika.desc(), Mittaus.id.desc())
        .limit(1)
        .correlate(Anturi)
        .scalar_subquery()
    )
    # LEFT JOIN (outerjoin) säilyttää laitteen ilman havaintoja.
    # Puuttuva olio muuttuu JSONissa nulliksi, 0 °C pysyy lukuna.
    haku = (
        select(Anturi, Mittaus)
        .select_from(Anturi)
        .join(Lohko)
        .outerjoin(Mittaus, Mittaus.id == uusin)
        .where(Lohko.tunniste == tunniste)
        .order_by(Anturi.id)
    )
    return [{"id": a.id, "tila": a.tila, "viimeisin_mittaus": m} for a, m in db.exec(haku)]


@router.post(
    "",
    response_model=schemas.LohkonTiedot,
    status_code=201,
    responses={
        409: {"model": schemas.Virhe, "description": "Lohko tai anturitunnus on jo käytössä."}
    },
    summary="Luo lohko ja sen ensimmäinen anturi",
)
def lisaa_lohko(tiedot: schemas.UusiLohko, db: Istunto):
    """Lohko syntyy vain, jos myös ensimmäinen anturi voidaan rekisteröidä."""
    # Sama palvelu kuin POST /anturit, mutta olemassa oleva kohde on tässä
    # ristiriita. Molemmat INSERTit kuuluvat riippuvuuden samaan istuntoon.
    rekisteroi(db, tiedot.ensimmainen_anturi.id, tiedot.tunniste, vain_uusi=True)
    return schemas.LohkonTiedot(tunniste=tiedot.tunniste)


@router.get("", response_model=list[schemas.LohkonTiedot], summary="Listaa lohkot")
def listaa_lohkot(db: Istunto):
    """Palauttaa nykyiset lohkot tunnistejärjestyksessä."""
    return db.exec(select(Lohko).order_by(Lohko.tunniste)).all()


@router.get(
    "/{tunniste}",
    response_model=schemas.LohkonTiedot,
    summary="Hae yksittäinen lohko",
    responses={404: {"model": schemas.Virhe, "description": "Lohkoa ei löytynyt."}},
)
def hae_lohko(tunniste: schemas.Lohko, db: Istunto):
    """Yksittäisen lohkon puuttuminen palauttaa 404:n. Anturilista voi olla tyhjä."""
    # UNIQUE takaa, että polun tunniste vastaa korkeintaan yhtä riviä.
    lohko = db.exec(select(Lohko).where(Lohko.tunniste == tunniste)).one_or_none()
    if lohko is None:
        raise HTTPException(404, "Lohkoa ei löytynyt.")
    return lohko
