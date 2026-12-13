"""Mittausreitit. Lukeminen tapahtuu anturin tiedoista tai lohkonäkymästä."""

from fastapi import APIRouter, HTTPException

import schemas
from database import Istunto, hae_anturi
from enums import Tila
from models import Mittaus, nyt
from rajaus import vain_parametrit
from schemas import ANTURIA_EI_LOYDY, Tunnus, Virhe

router = APIRouter(tags=["Mittaukset"], dependencies=[vain_parametrit()])


@router.post(
    "/anturit/{anturi_id}/mittaukset",
    status_code=201,
    response_model=schemas.Mittaus,
    responses={
        **ANTURIA_EI_LOYDY,
        409: {"model": Virhe, "description": "Anturi ei ole normaalitilassa."},
    },
    summary="Tallenna lämpötilamittaus",
)
def lisaa_mittaus(anturi_id: Tunnus, mittaus: schemas.UusiMittaus, db: Istunto):
    """Palvelin lisää vastaanottoajan UTC-ajassa. Lohkoa ei tarvita."""
    # Polku nimeää laitteen. JSON antaa vain lämpötilan. Sama kirjoituslukko
    # kattaa tilatarkistuksen, INSERTin ja yhteysajan päivityksen.
    anturi = hae_anturi(db, anturi_id)
    if anturi.tila != Tila.NORMAALI:
        raise HTTPException(409, "Vain normaalitilassa oleva anturi voi lähettää mittauksia.")
    hetki = nyt()
    havainto = Mittaus(anturi_id=anturi_id, lampotila=mittaus.lampotila, aika=hetki)
    db.add(havainto)
    anturi.viimeisin_yhteys = hetki
    # Vastaukseen tarvitaan tietokannan antama id jo ennen commitia.
    db.flush()
    return havainto


@router.delete(
    "/mittaukset/{mittaus_id}",
    response_model=schemas.Mittaus,
    summary="Poista yksi mittaus",
    responses={404: {"model": Virhe, "description": "Mittausta ei löytynyt."}},
)
def poista_mittaus(mittaus_id: Tunnus, db: Istunto):
    """Palauttaa poistetun mittauksen tiedot. Todellinen yhteysaika säilyy."""
    # ID yksilöi yhden havainnon. Poistaminen ei kumoa laitteen yhteydenottoa.
    havainto = db.get(Mittaus, mittaus_id)
    if havainto is None:
        raise HTTPException(404, "Mittausta ei löytynyt.")
    db.delete(havainto)
    return havainto
