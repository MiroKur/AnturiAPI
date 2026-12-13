"""Mittauksen vastaanotto ja yksittäisen tuloksen poistaminen."""

# APIRouter kokoaa reitit main.py:n include_router-kutsua varten.
# database.py tarjoaa yhteyden ja models.py määrittää viestien kentät.
from fastapi import APIRouter, HTTPException

from database import aikaleima, hae_anturi, yhteys
from models import ANTURIA_EI_LOYDY, Mittaus, Tunnus, UusiMittaus, Virhe
from rajaus import vain_parametrit

# Tämän reitittimen kaksi operaatiota muuttavat mittaustaulua. Lukuhaut kuuluvat anturin ja
# lohkon näkymiin tiedostossa anturit.py.
router = APIRouter(tags=["Mittaukset"], dependencies=[vain_parametrit()])


# POST luo joka kerta uuden rivin, vaikka arvo olisi sama. status_code koskee onnistumista ja
# responses kuvaa Swaggerissa tilaristiriidan.
@router.post(
    "/anturit/{anturi_id}/mittaukset",
    status_code=201,
    response_model=Mittaus,
    # ** tuo yhteisen 404-kuvauksen mukaan tämän reitin 409-virheen rinnalle.
    responses={**ANTURIA_EI_LOYDY, 409: {"model": Virhe, "description": "Anturi on virhetilassa."}},
    summary="Tallenna lämpötilamittaus",
)
# Esimerkiksi polusta /anturit/32/mittaukset saadaan anturi_id=32. JSON-rungosta rakennetaan
# UusiMittaus, jonka models.py on jo tarkistanut.
def lisaa_mittaus(anturi_id: Tunnus, mittaus: UusiMittaus):
    """Palvelin lisää vastaanottoajan UTC-ajassa. Lohkoa ei tarvita."""
    # Tila tarkistetaan ja mittaus lisätään saman kirjoitusvuoron aikana. Toinen pyyntö ei voi
    # vaihtaa tilaa näiden vaiheiden välissä.
    with yhteys(kirjoitus=True) as db:
        # database.py nostaa poikkeuksen 404, jos anturia ei löydy. Silloin seuraavia rivejä ei
        # suoriteta.
        anturi = hae_anturi(db, anturi_id)
        # Syöte on kelvollinen, mutta nykytila estää tallennuksen. Siksi 409 erotetaan syötteen
        # tarkistusvirheestä 422.
        if anturi["tila"] == "virhe":
            raise HTTPException(409, "Virhetilassa oleva anturi ei voi lähettää mittauksia.")
        # Palvelin määrää ajan. Sama arvo käytetään sekä tietokannassa että vastauksessa.
        aika = aikaleima()
        # Parametrien järjestys vastaa INSERT-lauseen sarakkeita. Mittauksen oma tunnus syntyy
        # automaattisesti tietokannassa.
        tulos = db.execute(
            """
            INSERT INTO mittaukset (anturi_id, lampotila, aika) VALUES (?, ?, ?)
        """,
            (anturi_id, mittaus.lampotila, aika),
        )
        # lastrowid kertoo juuri lisätyn mittauksen tunnuksen. Se tarvitaan myöhemmin poistossa.
        # Paluu sulkee with-lohkon, jolloin onnistunut lisäys vahvistetaan.
        return Mittaus(
            id=tulos.lastrowid, anturi_id=anturi_id, lampotila=mittaus.lampotila, aika=aika
        )


# Mittaus-ID on koko taulussa yksilöllinen. Erillistä anturin tunnusta ei tarvita.
@router.delete(
    "/mittaukset/{mittaus_id}",
    response_model=Mittaus,
    summary="Poista yksi mittaus",
    responses={404: {"model": Virhe, "description": "Mittausta ei löytynyt."}},
)
def poista_mittaus(mittaus_id: Tunnus):
    """Palauttaa poistetun mittauksen tiedot."""
    with yhteys(kirjoitus=True) as db:
        # Haetaan rivi ensin, jotta poistetut tiedot voidaan palauttaa asiakkaalle. Toisella
        # samalla poistopyynnöllä riviä ei enää löydy.
        rivi = db.execute("SELECT * FROM mittaukset WHERE id = ?", (mittaus_id,)).fetchone()
        if rivi is None:
            raise HTTPException(404, "Mittausta ei löytynyt.")
        # WHERE rajaa poiston yhteen mittaukseen. Anturi, sen historia ja muut mittaukset
        # säilyvät.
        db.execute("DELETE FROM mittaukset WHERE id = ?", (mittaus_id,))
        return dict(rivi)
