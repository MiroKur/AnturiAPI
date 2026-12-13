from fastapi import APIRouter, HTTPException

from database import aikaleima, hae_anturi, yhteys
from models import Mittaus, Tunnus, UusiMittaus, Virhe

router = APIRouter(tags=["Mittaukset"])


@router.post(
    "/anturit/{anturi_id}/mittaukset",
    status_code=201,
    response_model=Mittaus,
    responses={409: {"model": Virhe, "description": "Anturi on virhetilassa."}},
    summary="Tallenna lämpötilamittaus",
)
def lisaa_mittaus(anturi_id: Tunnus, mittaus: UusiMittaus):
    """Palvelin lisää vastaanottoajan UTC-ajassa. Lohkoa ei tarvita."""
    with yhteys(kirjoitus=True) as db:
        anturi = hae_anturi(db, anturi_id)
        if anturi["tila"] == "virhe":
            raise HTTPException(409, "Virhetilassa oleva anturi ei voi lähettää mittauksia.")
        aika = aikaleima()
        tulos = db.execute(
            """
            INSERT INTO mittaukset (anturi_id, lampotila, aika) VALUES (?, ?, ?)
        """,
            (anturi_id, mittaus.lampotila, aika),
        )
        return Mittaus(
            id=tulos.lastrowid, anturi_id=anturi_id, lampotila=mittaus.lampotila, aika=aika
        )


@router.delete("/mittaukset/{mittaus_id}", response_model=Mittaus, summary="Poista yksi mittaus")
def poista_mittaus(mittaus_id: Tunnus):
    """Palauttaa poistetun mittauksen tiedot."""
    with yhteys(kirjoitus=True) as db:
        rivi = db.execute("SELECT * FROM mittaukset WHERE id = ?", (mittaus_id,)).fetchone()
        if rivi is None:
            raise HTTPException(404, "Mittausta ei löytynyt.")
        db.execute("DELETE FROM mittaukset WHERE id = ?", (mittaus_id,))
        return dict(rivi)
