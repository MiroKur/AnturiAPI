"""SQLite-yhteys, tietokannan alustus ja yhteiset haut."""

# sqlite3 sisältyy Pythoniin. contextmanager muuttaa yield-funktion
# with-lohkossa käytettäväksi. Path muodostaa käyttöjärjestelmään sopivan polun.
import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from fastapi import HTTPException

# __file__ osoittaa tähän moduuliin. Näin tietokanta löytyy samasta paikasta myös silloin, kun
# käynnistyshakemisto vaihtuu.
TIETOKANTA = Path(__file__).with_name("anturit.sqlite3")


# Reitissä kirjoitettu with yhteys(...) as db kutsuu tätä funktiota. Tähti pakottaa nimeämään
# kirjoitus-valinnan, jotta kutsusta näkee, muuttaako reitti tietoja.
@contextmanager
def yhteys(*, kirjoitus: bool = False):
    # Oma yhteys kutakin käsittelyä varten. Lukon vapautumista odotetaan korkeintaan viisi
    # sekuntia ennen virhettä.
    db = sqlite3.connect(TIETOKANTA, timeout=5)
    # Row antaa sarakkeille nimet. Koodi voi lukea rivi["tila"] ilman oletusta sarakkeen
    # järjestysnumerosta.
    db.row_factory = sqlite3.Row
    try:
        # Viiteavainten valvonta asetetaan jokaiselle yhteydelle erikseen. Näin mittaus ei voi
        # viitata olemattomaan anturiin.
        db.execute("PRAGMA foreign_keys = ON")
        # Kirjoitusvuoro varataan ennen tilan tarkistusta. Virhe peruu koko muutoksen.
        # Normaali poistuminen vahvistaa muutokset (commit). Jos virhe lähtee with-lohkosta
        # ulos, SQLite peruu keskeneräiset muutokset (rollback).
        with db:
            db.execute("BEGIN IMMEDIATE" if kirjoitus else "BEGIN")
            # Ohjaus siirtyy reitin with-lohkoon. Sama yhteys palvelee kaikkia sen SQL-lauseita.
            yield db
    finally:
        # Yhteyden oma with hoitaa transaktion. finally sulkee yhteyden myös poikkeuksen
        # jälkeen.
        db.close()


# main.lifespan kutsuu alustusta joka käynnistyksellä. IF NOT EXISTS säilyttää aiemmat rivit,
# mutta olemassa olevan taulun rakenteen muuttaminen vaatisi erillisen muutoksen.
def alusta() -> None:
    with yhteys(kirjoitus=True) as db:
        # Anturin tunnus tulee laitteelta. Oletustila asetetaan tietokannassa, jotta uusi anturi
        # alkaa aina normaalitilasta.
        db.execute("""
            CREATE TABLE IF NOT EXISTS anturit (
                id INTEGER PRIMARY KEY CHECK (id > 0),
                lohko TEXT NOT NULL,
                tila TEXT NOT NULL DEFAULT 'normaali' CHECK (tila IN ('normaali', 'virhe'))
            )
        """)
        # AUTOINCREMENT estää poistetun mittaustunnuksen kierrätyksen. REFERENCES sitoo
        # jokaisen arvon olemassa olevaan laitteeseen.
        db.execute("""
            CREATE TABLE IF NOT EXISTS mittaukset (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                anturi_id INTEGER NOT NULL REFERENCES anturit(id),
                lampotila REAL NOT NULL,
                aika TEXT NOT NULL
            )
        """)
        # CHECK estää saman tilan kirjaamisen muutokseksi myös tietokannan tasolla.
        db.execute("""
            CREATE TABLE IF NOT EXISTS tilamuutokset (
                id INTEGER PRIMARY KEY,
                anturi_id INTEGER NOT NULL REFERENCES anturit(id),
                vanha_tila TEXT NOT NULL,
                uusi_tila TEXT NOT NULL,
                aika TEXT NOT NULL,
                CHECK (vanha_tila <> uusi_tila)
            )
        """)
        # Indeksi nopeuttaa lohkon hakua. Mittauksissa ja historiassa sarakejärjestys vastaa
        # hakua ensin anturin ja sitten ajan perusteella. Indeksit lisäävät kirjoitustyötä.
        db.execute("CREATE INDEX IF NOT EXISTS lohko_idx ON anturit(lohko)")
        db.execute("""CREATE INDEX IF NOT EXISTS mittaus_idx
                      ON mittaukset(anturi_id, aika, id)""")
        db.execute("""CREATE INDEX IF NOT EXISTS historia_idx
                      ON tilamuutokset(anturi_id, aika, id)""")
        db.execute("""CREATE INDEX IF NOT EXISTS virhe_idx
                      ON tilamuutokset(uusi_tila, aika, id)""")


# Yhteys saadaan kutsujalta, jotta luku kuuluu samaan transaktioon mahdollisen päivityksen
# kanssa. Sama puuttuvan tunnuksen tarkistus palvelee useita reittejä.
def hae_anturi(db: sqlite3.Connection, anturi_id: int) -> dict:
    # Reitit antavat tunnuksen polusta tai juuri lisätystä anturista.
    # WHERE vertaa pääavainta arvoon, jota ei tulkita SQL-koodiksi.
    # Kysymysmerkki on arvon paikkamerkki. Pilkku tekee lausekkeesta (anturi_id,) yhden alkion
    # tuplen. fetchone riittää, koska pääavain on yksilöllinen.
    rivi = db.execute("SELECT * FROM anturit WHERE id = ?", (anturi_id,)).fetchone()
    if rivi is None:
        raise HTTPException(404, "Anturia ei löytynyt.")
    return dict(rivi)


def aikaleima(aika: datetime | None = None) -> str:
    """Vakiopituinen UTC-aika säilyttää aikajärjestyksen myös tekstivertailussa."""
    # Tallennuksessa käytetään kuluvaa aikaa. rajaus.py antaa tähän käyttäjän aikarajan, jotta
    # tietokannan arvot ja haun rajat ovat samassa muodossa.
    hetki = aika or datetime.now(UTC)
    return hetki.astimezone(UTC).isoformat(timespec="microseconds")
