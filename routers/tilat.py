from fastapi import APIRouter

from database import aikaleima, hae_anturi, yhteys
from models import Anturi, Tila, Tilamuutos, TilanVaihto, Tunnus, Virheilmoitus
from rajaus import Aikavali

router = APIRouter(tags=["Tilat ja virheet"])


def aseta_tila(anturi_id: int, uusi_tila: Tila):
    with yhteys(kirjoitus=True) as db:
        anturi = hae_anturi(db, anturi_id)
        if anturi["tila"] == uusi_tila:
            return anturi
        db.execute("UPDATE anturit SET tila = ? WHERE id = ?", (uusi_tila, anturi_id))
        db.execute(
            """
            INSERT INTO tilamuutokset (anturi_id, vanha_tila, uusi_tila, aika)
            VALUES (?, ?, ?, ?)
        """,
            (anturi_id, anturi["tila"], uusi_tila, aikaleima()),
        )
        return hae_anturi(db, anturi_id)


@router.post(
    "/anturit/{anturi_id}/virheet",
    response_model=Anturi,
    summary="Ilmoita anturin havaitsema virhe",
)
def ilmoita_virhe(anturi_id: Tunnus, ilmoitus: Virheilmoitus):
    """Anturin viesti voi asettaa vain virhetilan. Toistuva ilmoitus pitää tilan ennallaan."""
    return aseta_tila(anturi_id, ilmoitus.tila)


@router.put("/anturit/{anturi_id}/tila", response_model=Anturi, summary="Aseta tila hallinnasta")
def vaihda_tila(anturi_id: Tunnus, tiedot: TilanVaihto):
    """Hallinnasta voidaan palauttaa tarkastettu anturi normaalitilaan."""
    return aseta_tila(anturi_id, tiedot.tila)


@router.get(
    "/anturit/{anturi_id}/tilamuutokset",
    response_model=list[Tilamuutos],
    summary="Listaa anturin tilamuutokset vanhimmasta alkaen",
)
def tilamuutokset(anturi_id: Tunnus):
    with yhteys() as db:
        hae_anturi(db, anturi_id)
        rivit = db.execute(
            """
            SELECT anturi_id, vanha_tila, uusi_tila, aika FROM tilamuutokset
            WHERE anturi_id = ? ORDER BY aika, id
        """,
            (anturi_id,),
        )
        return [dict(rivi) for rivi in rivit]


@router.get(
    "/virheet",
    response_model=list[Tilamuutos],
    summary="Hae virheiden alkamishetket graafia varten",
)
def virheet(vali: Aikavali, anturi_id: Tunnus | None = None):
    """Yksi piste kutakin virhetilaan siirtymistä kohti aikajärjestyksessä.
    Palautumiset eivät sisälly tulokseen. Aikavälin päätepisteet ovat mukana."""
    with yhteys() as db:
        sql = """
            SELECT anturi_id, vanha_tila, uusi_tila, aika FROM tilamuutokset
            WHERE uusi_tila = 'virhe'
        """
        arvot = []
        if anturi_id is not None:
            hae_anturi(db, anturi_id)
            sql += " AND anturi_id = ?"
            arvot.append(anturi_id)
        if vali is not None:
            sql += " AND aika BETWEEN ? AND ?"
            arvot.extend(vali)
        rivit = db.execute(sql + " ORDER BY aika, id", arvot)
        return [dict(rivi) for rivi in rivit]
