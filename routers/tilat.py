"""Laitteen ja hallinnan reitit rajaavat eri syötteet ennen yhteistä tilapalvelua."""

from typing import Annotated

from fastapi import APIRouter, Query
from sqlmodel import select

import schemas
from database import Istunto, hae_anturi
from enums import Lahde, Tila
from models import Lohko, Tilamuutos, nyt
from rajaus import Aikavali, vain_parametrit
from schemas import ANTURIA_EI_LOYDY, Tunnus, Virhe
from services.tilat import aseta_tila

router = APIRouter(tags=["Tilat ja virheet"], responses=ANTURIA_EI_LOYDY)
RISTIRIITA = {409: {"model": Virhe, "description": "Tilasiirtymä ei ole sallittu."}}


def paivita(db: Istunto, anturi_id: int, tila: Tila, lahde: Lahde) -> schemas.Anturi:
    """Lue tuore tila kirjoituslukon alla ja rakenna vanhan API:n mukainen vastaus."""
    anturi = hae_anturi(db, anturi_id)
    aseta_tila(db, anturi, tila, lahde, nyt())
    lohko = db.get(Lohko, anturi.lohko_id)
    return schemas.Anturi(id=anturi.id, lohko=lohko.tunniste, tila=anturi.tila)


@router.post(
    "/anturit/{anturi_id}/virheet",
    response_model=schemas.Anturi,
    dependencies=[vain_parametrit()],
    responses=RISTIRIITA,
    summary="Ilmoita anturin havaitsema virhe",
)
def ilmoita_virhe(anturi_id: Tunnus, ilmoitus: schemas.Virheilmoitus, db: Istunto):
    """Anturin viesti voi asettaa vain virhetilan. Toistuva ilmoitus pitää tilan ennallaan."""
    # Lähde tulee reitiltä. Viestin tila on tarkistettu Literal-arvoksi.
    return paivita(db, anturi_id, Tila(ilmoitus.tila), Lahde.ANTURI)


@router.put(
    "/anturit/{anturi_id}/tila",
    response_model=schemas.Anturi,
    dependencies=[vain_parametrit()],
    responses=RISTIRIITA,
    summary="Aseta tila hallinnasta",
)
def vaihda_tila(anturi_id: Tunnus, tiedot: schemas.TilanVaihto, db: Istunto):
    """Vain hallintareitillä voi palauttaa tarkastetun anturin normaaliksi."""
    return paivita(db, anturi_id, tiedot.tila, Lahde.HALLINTA)


@router.get(
    "/anturit/{anturi_id}/tilamuutokset",
    dependencies=[vain_parametrit()],
    response_model=list[schemas.Tilamuutos],
    summary="Listaa anturin tilamuutokset vanhimmasta alkaen",
)
def tilamuutokset(anturi_id: Tunnus, db: Istunto):
    """Näyttää siirtymät lähteineen ja syineen. Alkuperäinen normaalitila ei ole muutos."""
    # Erotetaan tuntematon laite (404) tunnetusta ilman siirtymiä ([]).
    hae_anturi(db, anturi_id)
    return db.exec(
        select(Tilamuutos)
        .where(Tilamuutos.anturi_id == anturi_id)
        .order_by(Tilamuutos.aika, Tilamuutos.id)
    ).all()


@router.get(
    "/virheet",
    dependencies=[vain_parametrit("alku", "loppu", "anturi_id")],
    response_model=list[schemas.Tilamuutos],
    summary="Hae virheiden alkamishetket graafia varten",
)
def virheet(
    vali: Aikavali,
    db: Istunto,
    anturi_id: Annotated[Tunnus | None, Query(description="Rajaa yhden anturin vikoihin.")] = None,
):
    """Yksi piste kutakin virhetilaan siirtymistä kohti. Aikavälin päätepisteet ovat mukana."""
    # Historia sisältää jo päättyneetkin viat. where lisää halutut ehdot
    # parametrisoituina ennen kyselyn suorittamista.
    haku = select(Tilamuutos).where(Tilamuutos.uusi_tila == Tila.VIRHE)
    if anturi_id is not None:
        hae_anturi(db, anturi_id)
        haku = haku.where(Tilamuutos.anturi_id == anturi_id)
    if vali is not None:
        haku = haku.where(Tilamuutos.aika.between(*vali))
    return db.exec(haku.order_by(Tilamuutos.aika, Tilamuutos.id)).all()
