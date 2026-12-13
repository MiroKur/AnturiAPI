from fastapi import APIRouter, HTTPException

from database import hae_anturi, yhteys
from models import (
    Anturi,
    AnturinTiedot,
    Lohko,
    LohkonAnturi,
    LohkonVaihto,
    Tila,
    Tunnus,
    UusiAnturi,
    Virhe,
)
from rajaus import Aikavali

router = APIRouter(tags=["Anturit ja lohkot"])


@router.post(
    "/anturit",
    status_code=201,
    response_model=Anturi,
    responses={409: {"model": Virhe, "description": "Tunnus on jo käytössä."}},
    summary="Lisää normaalitilassa oleva anturi",
)
def lisaa_anturi(anturi: UusiAnturi):
    with yhteys(kirjoitus=True) as db:
        tulos = db.execute(
            "INSERT INTO anturit (id, lohko) VALUES (?, ?) ON CONFLICT(id) DO NOTHING",
            (anturi.id, anturi.lohko),
        )
        if tulos.rowcount == 0:
            raise HTTPException(409, "Anturin tunnus on jo käytössä.")
        return hae_anturi(db, anturi.id)


@router.get(
    "/anturit", response_model=list[Anturi], summary="Listaa anturit tai suodata nykytilan mukaan"
)
def listaa_anturit(tila: Tila | None = None):
    with yhteys() as db:
        if tila is None:
            rivit = db.execute("SELECT * FROM anturit ORDER BY id")
        else:
            rivit = db.execute("SELECT * FROM anturit WHERE tila = ? ORDER BY id", (tila,))
        return [dict(rivi) for rivi in rivit]


@router.get(
    "/anturit/{anturi_id}", response_model=AnturinTiedot, summary="Hae anturi mittauksineen"
)
def anturin_tiedot(anturi_id: Tunnus, vali: Aikavali):
    """Ilman aikarajoja palautetaan 10 uusinta mittausta. Yksikin raja poistaa
    lukumäärärajan. Molemmat päätepisteet ovat mukana. Uusin mittaus tulee ensin."""
    with yhteys() as db:
        anturi = hae_anturi(db, anturi_id)
        if vali is None:
            rivit = db.execute(
                """
                SELECT * FROM mittaukset WHERE anturi_id = ?
                ORDER BY aika DESC, id DESC LIMIT 10
            """,
                (anturi_id,),
            )
        else:
            rivit = db.execute(
                """
                SELECT * FROM mittaukset WHERE anturi_id = ? AND aika BETWEEN ? AND ?
                ORDER BY aika DESC, id DESC
            """,
                (anturi_id, *vali),
            )
        anturi["mittaukset"] = [dict(rivi) for rivi in rivit]
        return anturi


@router.put(
    "/anturit/{anturi_id}/lohko", response_model=Anturi, summary="Siirrä anturi toiseen lohkoon"
)
def vaihda_lohko(anturi_id: Tunnus, tiedot: LohkonVaihto):
    with yhteys(kirjoitus=True) as db:
        db.execute("UPDATE anturit SET lohko = ? WHERE id = ?", (tiedot.lohko, anturi_id))
        return hae_anturi(db, anturi_id)


@router.get(
    "/lohkot/{lohko}/anturit",
    response_model=list[LohkonAnturi],
    summary="Hae lohkon anturit ja niiden uusimmat mittaukset",
)
def lohkon_anturit(lohko: Lohko):
    """Jos anturilla ei ole mittauksia, viimeisin_mittaus on null. Tyhjä lohko palauttaa []."""
    with yhteys() as db:
        # LEFT JOIN säilyttää myös ne anturit, joille ei löydy mittausriviä.
        rivit = db.execute(
            """
            SELECT a.id, a.tila, m.id AS mittaus_id, m.lampotila, m.aika
            FROM anturit AS a
            LEFT JOIN mittaukset AS m ON m.id = (
                SELECT id FROM mittaukset WHERE anturi_id = a.id
                ORDER BY aika DESC, id DESC LIMIT 1
            )
            WHERE a.lohko = ? ORDER BY a.id
        """,
            (lohko,),
        )
        tulos = []
        for rivi in rivit:
            mittaus = None
            if rivi["mittaus_id"] is not None:
                mittaus = {
                    "id": rivi["mittaus_id"],
                    "anturi_id": rivi["id"],
                    "lampotila": rivi["lampotila"],
                    "aika": rivi["aika"],
                }
            tulos.append({"id": rivi["id"], "tila": rivi["tila"], "viimeisin_mittaus": mittaus})
        return tulos
