"""Lohkonäkymät. main.py rekisteröi reitit samaan sovellukseen kuin anturit."""

from fastapi import APIRouter
from sqlmodel import select

import schemas
from database import Istunto
from models import Anturi, Lohko, Mittaus
from rajaus import vain_parametrit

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
