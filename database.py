"""SQLite-yhteys, tietokannan alustus ja yhteiset haut."""

import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from fastapi import HTTPException

TIETOKANTA = Path(__file__).with_name("anturit.sqlite3")


@contextmanager
def yhteys(*, kirjoitus=False):
    db = sqlite3.connect(TIETOKANTA, timeout=5)
    db.row_factory = sqlite3.Row
    try:
        db.execute("PRAGMA foreign_keys = ON")
        # Kirjoitusvuoro varataan ennen tilan tarkistusta. Virhe peruu koko muutoksen.
        with db:
            db.execute("BEGIN IMMEDIATE" if kirjoitus else "BEGIN")
            yield db
    finally:
        db.close()


def alusta():
    with yhteys(kirjoitus=True) as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS anturit (
                id INTEGER PRIMARY KEY CHECK (id > 0),
                lohko TEXT NOT NULL,
                tila TEXT NOT NULL DEFAULT 'normaali' CHECK (tila IN ('normaali', 'virhe'))
            )
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS mittaukset (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                anturi_id INTEGER NOT NULL REFERENCES anturit(id),
                lampotila REAL NOT NULL,
                aika TEXT NOT NULL
            )
        """)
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
        db.execute("CREATE INDEX IF NOT EXISTS lohko_idx ON anturit(lohko)")
        db.execute("""CREATE INDEX IF NOT EXISTS mittaus_idx
                      ON mittaukset(anturi_id, aika, id)""")
        db.execute("""CREATE INDEX IF NOT EXISTS historia_idx
                      ON tilamuutokset(anturi_id, aika, id)""")
        db.execute("""CREATE INDEX IF NOT EXISTS virhe_idx
                      ON tilamuutokset(uusi_tila, aika, id)""")


def hae_anturi(db, anturi_id: int) -> dict:
    rivi = db.execute("SELECT * FROM anturit WHERE id = ?", (anturi_id,)).fetchone()
    if rivi is None:
        raise HTTPException(404, "Anturia ei löytynyt.")
    return dict(rivi)


def aikaleima(aika: datetime | None = None) -> str:
    """Vakiopituinen UTC-aika säilyttää aikajärjestyksen myös tekstivertailussa."""
    hetki = aika or datetime.now(UTC)
    return hetki.astimezone(UTC).isoformat(timespec="microseconds")
