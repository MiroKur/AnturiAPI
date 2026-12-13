"""Anturin ilmoitus, hallinnan tilanvaihto ja historian lukeminen."""

# APIRouter kokoaa reitit main.py:n include_router-kutsua varten.
# database.py tarjoaa yhteyden ja models.py määrittää viestien kentät.
from typing import Annotated

from fastapi import APIRouter, Query

from database import aikaleima, hae_anturi, yhteys
from models import ANTURIA_EI_LOYDY, Anturi, Tila, Tilamuutos, TilanVaihto, Tunnus, Virheilmoitus
from rajaus import Aikavali, vain_parametrit

# Reititin tarjoaa erilliset polut laitteen ilmoitukselle, hallinnalle ja tapahtumien
# lukemiselle.
router = APIRouter(tags=["Tilat ja virheet"], responses=ANTURIA_EI_LOYDY)


# Tällä apufunktiolla ei ole reittikoristetta. Sekä POST että PUT kutsuvat sitä, jotta
# kirjaussäännöt pysyvät samoina.
def aseta_tila(anturi_id: int, uusi_tila: Tila):
    with yhteys(kirjoitus=True) as db:
        anturi = hae_anturi(db, anturi_id)
        # Aikainen paluu tekee saman ilmoituksen uusinnasta vaarattoman. Historiaan tulee rivi
        # vain aidosta tilanvaihdosta.
        if anturi["tila"] == uusi_tila:
            return anturi
        # UPDATE muuttaa tietokantaa. Aiemmin haettu sanakirja säilyttää vanhan tilan, jota
        # tarvitaan seuraavan INSERT-lauseen historiarivillä.
        db.execute("UPDATE anturit SET tila = ? WHERE id = ?", (uusi_tila, anturi_id))
        # Jos tämä toinen kirjoitus epäonnistuu, database.yhteys peruu myös ensimmäisen. Näin
        # nykytila ei voi vaihtua ilman historiatietoa.
        db.execute(
            """
            INSERT INTO tilamuutokset (anturi_id, vanha_tila, uusi_tila, aika)
            VALUES (?, ?, ?, ?)
        """,
            (anturi_id, anturi["tila"], uusi_tila, aikaleima()),
        )
        # Haetaan päivitetty tila, sillä paikallinen sanakirja sisältää yhä vanhan arvon.
        return hae_anturi(db, anturi_id)


@router.post(
    "/anturit/{anturi_id}/virheet",
    response_model=Anturi,
    dependencies=[vain_parametrit()],
    summary="Ilmoita anturin havaitsema virhe",
)
# Virheilmoitus sallii ainoastaan arvon virhe. Laitteen lähettämä normaali hylätään ennen
# aseta_tila-kutsua.
def ilmoita_virhe(anturi_id: Tunnus, ilmoitus: Virheilmoitus):
    """Anturin viesti voi asettaa vain virhetilan. Toistuva ilmoitus pitää tilan ennallaan."""
    return aseta_tila(anturi_id, ilmoitus.tila)


@router.put(
    "/anturit/{anturi_id}/tila",
    response_model=Anturi,
    dependencies=[vain_parametrit()],
    summary="Aseta tila hallinnasta",
)
# Hallinnan TilanVaihto sallii myös normaalitilan. Reittien jako ei yksinään rajaa sitä, kuka
# voi kutsua hallintaa.
def vaihda_tila(anturi_id: Tunnus, tiedot: TilanVaihto):
    """Hallinnasta voidaan palauttaa tarkastettu anturi normaalitilaan."""
    return aseta_tila(anturi_id, tiedot.tila)


@router.get(
    "/anturit/{anturi_id}/tilamuutokset",
    dependencies=[vain_parametrit()],
    response_model=list[Tilamuutos],
    summary="Listaa anturin tilamuutokset vanhimmasta alkaen",
)
# Anturin olemassaolo tarkistetaan ennen historian lukua. ORDER BY ilman DESC-määrettä kertoo
# tapahtumat vanhimmasta uusimpaan.
def tilamuutokset(anturi_id: Tunnus):
    """Näyttää siirtymät molempiin suuntiin. Alkuperäinen normaalitila ei ole muutos."""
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
    dependencies=[vain_parametrit("alku", "loppu", "anturi_id")],
    response_model=list[Tilamuutos],
    summary="Hae virheiden alkamishetket graafia varten",
)
# Graafi tarvitsee vikojen alut, myös jo korjatut viat. Siksi haku käyttää tilamuutoksia eikä
# anturit-taulun nykytilaa.
def virheet(
    vali: Aikavali,
    anturi_id: Annotated[Tunnus | None, Query(description="Rajaa yhden anturin vikoihin.")] = None,
):
    """Yksi piste kutakin virhetilaan siirtymistä kohti aikajärjestyksessä.
    Palautumiset eivät sisälly tulokseen. Aikavälin päätepisteet ovat mukana."""
    with yhteys() as db:
        sql = """
            SELECT anturi_id, vanha_tila, uusi_tila, aika FROM tilamuutokset
            WHERE uusi_tila = 'virhe'
        """
        # Kyselyyn lisätään vain ennalta kirjoitettuja ehtoja. Käyttäjän arvot sidotaan
        # paikkamerkkeihin samassa järjestyksessä kuin ehdot lisätään.
        arvot = []
        if anturi_id is not None:
            hae_anturi(db, anturi_id)
            sql += " AND anturi_id = ?"
            arvot.append(anturi_id)
        if vali is not None:
            sql += " AND aika BETWEEN ? AND ?"
            # extend lisää alku- ja loppuajan erillisinä arvoina kahteen paikkamerkkiin. append
            # lisäisi koko parin yhtenä alkiona.
            arvot.extend(vali)
        rivit = db.execute(sql + " ORDER BY aika, id", arvot)
        return [dict(rivi) for rivi in rivit]
