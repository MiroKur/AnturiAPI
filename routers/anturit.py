"""Anturin luonti, haku ja siirto. main.py liittää routerin sovellukseen."""

from typing import Annotated

from fastapi import APIRouter, Query
from sqlmodel import select

import schemas
from database import Istunto, hae_anturi
from enums import Tila
from models import Anturi, Lohko, Mittaus
from rajaus import Aikavali, vain_parametrit
from schemas import ANTURIA_EI_LOYDY, Tunnus, Virhe
from services.lohkot import rekisteroi, siirra

router = APIRouter(tags=["Anturit"])


@router.post(
    "/anturit",
    dependencies=[vain_parametrit()],
    status_code=201,
    response_model=schemas.Anturi,
    responses={409: {"model": Virhe, "description": "Tunnus on jo käytössä."}},
    summary="Lisää normaalitilassa oleva anturi",
)
def lisaa_anturi(anturi: schemas.UusiAnturi, db: Istunto):
    """Anna laitteen oma tunnus ja lohko. Puuttuva lohko syntyy samalla."""
    # Pydantic on tarkistanut JSONin. Palauta käyttäjän tuntema lohkon nimi
    # sisäisen lohko_id:n sijasta, jotta vanhat asiakkaat toimivat edelleen.
    uusi = rekisteroi(db, anturi.id, anturi.lohko)
    return schemas.Anturi(id=uusi.id, lohko=anturi.lohko, tila=uusi.tila)


@router.get(
    "/anturit",
    response_model=list[schemas.Anturi],
    dependencies=[vain_parametrit("tila")],
    summary="Listaa anturit tai suodata nykytilan mukaan",
)
def listaa_anturit(
    db: Istunto,
    tila: Annotated[Tila | None, Query(description="Rajaa nykytilan perusteella.")] = None,
):
    """Palauttaa anturit tunnusjärjestyksessä ilman mittauksia. Tyhjä tulos on []."""
    # JOIN käyttää pakollista viitettä. Lohkotunnisteet saadaan yhdellä
    # kyselyllä erillisten laitekohtaisten hakujen sijasta.
    haku = select(Anturi, Lohko.tunniste).join(Lohko).order_by(Anturi.id)
    if tila is not None:
        haku = haku.where(Anturi.tila == tila)
    return [schemas.Anturi(id=a.id, tila=a.tila, lohko=nimi) for a, nimi in db.exec(haku)]


@router.get(
    "/anturit/{anturi_id}",
    response_model=schemas.AnturinTiedot,
    responses=ANTURIA_EI_LOYDY,
    dependencies=[vain_parametrit("alku", "loppu")],
    summary="Hae anturi mittauksineen",
)
def anturin_tiedot(anturi_id: Tunnus, vali: Aikavali, db: Istunto):
    """Ilman aikarajoja palautetaan 10 uusinta mittausta. Yksikin raja poistaa
    lukumäärärajan. Molemmat päätepisteet ovat mukana. Uusin mittaus tulee ensin."""
    anturi = hae_anturi(db, anturi_id)
    # rajaus.aikavali tuottaa UTC-rajat. DESC järjestää uusimman ensin,
    # saman aikaleiman tapauksessa suurempi mittaustunnus ratkaisee.
    haku = (
        select(Mittaus)
        .where(Mittaus.anturi_id == anturi_id)
        .order_by(Mittaus.aika.desc(), Mittaus.id.desc())
    )
    if vali is None:
        haku = haku.limit(10)
    else:
        haku = haku.where(Mittaus.aika.between(*vali))
    return {
        "id": anturi.id,
        "tila": anturi.tila,
        "lohko": db.get(Lohko, anturi.lohko_id).tunniste,
        "mittaukset": db.exec(haku).all(),
    }


@router.put(
    "/anturit/{anturi_id}/lohko",
    response_model=schemas.Anturi,
    responses=ANTURIA_EI_LOYDY,
    dependencies=[vain_parametrit()],
    summary="Siirrä anturi toiseen lohkoon",
)
def vaihda_lohko(anturi_id: Tunnus, tiedot: schemas.LohkonVaihto, db: Istunto):
    """Korvaa nykyisen lohkon. Tyhjäksi jäävä lähtölohko poistuu."""
    # Polun id valitsee laitteen. JSON voi muuttaa vain sen sijaintia.
    anturi = siirra(db, anturi_id, tiedot.lohko)
    return schemas.Anturi(id=anturi.id, tila=anturi.tila, lohko=tiedot.lohko)
