"""Erikseen ajettava kopiointi version 31fccc3 kannasta. Pysäytä palvelin ensin."""

import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import mkdtemp

from database import TIETOKANTA, alusta, luo_engine
from models import nyt

# Hyväksy vain lähtöversion tunnetut sarakkeet. Uudempia tietoja ei saa
# pudottaa vahingossa, vaikka ohjelma ajettaisiin väärälle tiedostolle.
VANHA = {
    "anturit": {"id", "lohko", "tila"},
    "mittaukset": {"id", "anturi_id", "lampotila", "aika"},
    "tilamuutokset": {"id", "anturi_id", "vanha_tila", "uusi_tila", "aika"},
}


def varmista(lahde: Path, kopio: Path) -> None:
    """Avaa alkuperäinen vain lukuun. backup huomioi myös SQLite-lokit."""
    with closing(sqlite3.connect(lahde.resolve().as_uri() + "?mode=ro", uri=True)) as vanha:
        rakenne = {}
        for (nimi,) in vanha.execute("SELECT name FROM sqlite_master WHERE type='table'"):
            if nimi != "sqlite_sequence":
                rakenne[nimi] = {
                    r[0] for r in vanha.execute("SELECT name FROM pragma_table_info(?)", (nimi,))
                }
        if rakenne != VANHA:
            raise ValueError("Lähde ei vastaa version 31fccc3 tietokantaa.")
        # Uusi hakemisto varataan siirrä-funktiossa jokaiselle ajolle.
        with closing(sqlite3.connect(kopio)) as varmistus:
            vanha.backup(varmistus)
            if varmistus.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise ValueError("Varmistuksen eheystarkistus epäonnistui.")


def siirra(lahde: Path) -> Path:
    """Palauta uusi tiedosto vasta onnistuneen tarkistuksen ja commitin jälkeen."""
    kansio = Path(mkdtemp(prefix="siirto-", dir=lahde.parent))
    kopio = kansio / "varmistus.sqlite3"
    varmista(lahde, kopio)
    kesken = kansio / "kesken.sqlite3"
    engine = luo_engine(kesken)
    try:
        alusta(engine)
        with engine.begin() as db:
            # ATTACH mahdollistaa kopioinnin suoraan SQLitessä ilman, että
            # kaikkia mittauksia tarvitsee lukea Pythonin muistiin.
            sql = db.exec_driver_sql
            sql("ATTACH DATABASE ? AS vanha", (kopio.resolve().as_uri() + "?mode=ro",))
            sql("BEGIN IMMEDIATE")
            sql("INSERT INTO lohkot(tunniste) SELECT DISTINCT lohko FROM vanha.anturit")
            # Vanhalla anturilla ei ole tunnettua luontiaikaa. Viimeisin
            # säilynyt mittaus on viimeinen todennettava yhteys. Ensimmäinen
            # valvontajakso alkaa siirrosta, vaikka mittaus olisi hyvin vanha.
            sql(
                """
                INSERT INTO anturit(id, lohko_id, tila, luotu, viimeisin_yhteys, valvonta_alkanut)
                SELECT a.id, l.id, a.tila, NULL,
                       (SELECT MAX(aika) FROM vanha.mittaukset WHERE anturi_id = a.id), ?
                FROM vanha.anturit AS a JOIN lohkot AS l ON l.tunniste = a.lohko
            """,
                (nyt().isoformat(timespec="microseconds"),),
            )
            sql("""INSERT INTO mittaukset(id, anturi_id, lampotila, aika)
                   SELECT id, anturi_id, lampotila, aika FROM vanha.mittaukset""")
            # Myös jo poistetun suurimman tunnuksen pitää pysyä varattuna.
            sql("DELETE FROM sqlite_sequence WHERE name='mittaukset'")
            sql("""INSERT INTO sqlite_sequence(name, seq)
                   SELECT name, seq FROM vanha.sqlite_sequence WHERE name='mittaukset'""")
            sql("""INSERT INTO tilamuutokset
                     (id, anturi_id, vanha_tila, uusi_tila, aika, lahde, syy)
                   SELECT id, anturi_id, vanha_tila, uusi_tila, aika, 'tuntematon', 'tuntematon'
                   FROM vanha.tilamuutokset""")
            if sql("PRAGMA main.foreign_key_check").first() or sql(
                "PRAGMA main.integrity_check"
            ).all() != [("ok",)]:
                raise ValueError("Uuden tietokannan eheystarkistus epäonnistui.")
    finally:
        engine.dispose()
    return kesken.rename(kansio / "uusi.sqlite3")


if __name__ == "__main__":
    # Käynnistys ei koskaan suorita migraatiota. Käyttäjä ottaa kopion
    # käyttöön vasta tarkistettuaan tuloksen readme.md:n mukaisesti.
    uusi = siirra(TIETOKANTA)
    print("Varmistus ja valmis uusi tietokanta ovat kansiossa", uusi.parent)
