"""Siirtymätestit käyttävät vain testikohtaisen väliaikaishakemiston tiedostoja."""

import sqlite3
import unittest
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from sqlalchemy.exc import IntegrityError
from sqlmodel import select

from database import alusta, luo_engine, transaktio
from enums import Lahde, Syy, Tila
from migraatio import siirra
from models import Anturi, Lohko, Mittaus, Tilamuutos, nyt


class KantaTestit(unittest.TestCase):
    def setUp(self):
        self.polku = Path(self.enterContext(TemporaryDirectory())) / "anturit.sqlite3"

    def vanha(self):
        # Lähtöversion sarakkeet, kaksi saman lohkon laitetta ja yksi muu.
        # Tunnus 80 on käytetty ja poistettu juuri ennen siirtymää.
        with closing(sqlite3.connect(self.polku)) as db:
            db.executescript("""
                CREATE TABLE anturit(id INTEGER PRIMARY KEY, lohko TEXT, tila TEXT);
                CREATE TABLE mittaukset(id INTEGER PRIMARY KEY AUTOINCREMENT,
                    anturi_id INTEGER REFERENCES anturit(id), lampotila REAL, aika TEXT);
                CREATE TABLE tilamuutokset(id INTEGER PRIMARY KEY, anturi_id INTEGER
                    REFERENCES anturit(id), vanha_tila TEXT, uusi_tila TEXT, aika TEXT);
                INSERT INTO anturit VALUES (32,'A','normaali'),(11,'A','virhe'),(2,'B','normaali');
                INSERT INTO mittaukset VALUES (7,32,0,'2026-01-01T10:00:00.123456+00:00'),
                    (80,32,10,'2026-01-01T11:00:00.000000+00:00');
                DELETE FROM mittaukset WHERE id=80;
                INSERT INTO tilamuutokset VALUES (8,11,'normaali','virhe','2026-01-02T10:00:00.000000+00:00');
            """)

    def test_tyhja_ja_viiteavaimet(self):
        engine = luo_engine(self.polku)
        alusta(engine)
        alusta(engine)
        for _ in range(2):
            # NullPool avaa kummallakin kierroksella uuden fyysisen yhteyden.
            with engine.connect() as db:
                self.assertEqual(db.exec_driver_sql("PRAGMA foreign_keys").scalar(), 1)
        with self.assertRaises(IntegrityError), transaktio(engine, kirjoitus=True) as db:
            db.add(Anturi(id=1, lohko_id=999, valvonta_alkanut=nyt()))

    def test_kopio_ja_uudelleenkaynnistys(self):
        self.vanha()
        alkuperainen = self.polku.read_bytes()
        with self.assertRaises(RuntimeError):
            alusta(luo_engine(self.polku))
        alku = nyt()
        uusi = siirra(self.polku)
        self.assertEqual(self.polku.read_bytes(), alkuperainen)
        with closing(sqlite3.connect(uusi.parent / "varmistus.sqlite3")) as varmistus:
            self.assertEqual(varmistus.execute("SELECT COUNT(*) FROM anturit").fetchone(), (3,))
        engine = luo_engine(uusi)
        with transaktio(engine, kirjoitus=False) as db:
            self.assertEqual(set(db.exec(select(Lohko.tunniste))), {"A", "B"})
            a = db.get(Anturi, 32)
            self.assertEqual(a.lohko_id, db.get(Anturi, 11).lohko_id)
            self.assertIsNone(a.luotu)
            self.assertIsNone(db.get(Anturi, 2).viimeisin_yhteys)
            self.assertEqual(db.get(Anturi, 11).tila, Tila.VIRHE)
            jakso = a.valvonta_alkanut
            self.assertLessEqual(alku, jakso)
            self.assertLessEqual(jakso, nyt())
            m = db.get(Mittaus, 7)
            self.assertEqual(
                (m.anturi_id, m.lampotila, m.aika),
                (32, 0, datetime(2026, 1, 1, 10, 0, 0, 123456, UTC)),
            )
            self.assertEqual(a.viimeisin_yhteys, m.aika)
            t = db.get(Tilamuutos, 8)
            self.assertEqual(
                (t.anturi_id, t.vanha_tila, t.uusi_tila, t.aika),
                (11, Tila.NORMAALI, Tila.VIRHE, datetime(2026, 1, 2, 10, tzinfo=UTC)),
            )
            self.assertEqual((t.lahde, t.syy), (Lahde.TUNTEMATON, Syy.TUNTEMATON))
        alusta(engine)
        with transaktio(engine, kirjoitus=True) as db:
            self.assertEqual(db.get(Anturi, 32).valvonta_alkanut, jakso)
            mittaus = Mittaus(anturi_id=32, lampotila=1, aika=nyt())
            db.add(mittaus)
            db.flush()
            self.assertGreater(mittaus.id, 80)
        # Kumpikaan lapsitaulu ei saa sallia ketjupoistoa.
        for tunnus in (11, 32):
            with self.assertRaises(IntegrityError), transaktio(engine, kirjoitus=True) as db:
                db.delete(db.get(Anturi, tunnus))

    def test_viallinen_lahde(self):
        self.vanha()
        with closing(sqlite3.connect(self.polku)) as db:
            db.execute("UPDATE mittaukset SET anturi_id=999")
            db.commit()
        sisalto = self.polku.read_bytes()
        with self.assertRaises(IntegrityError):
            siirra(self.polku)
        self.assertEqual(sisalto, self.polku.read_bytes())
        self.assertFalse(list(self.polku.parent.glob("*/uusi.sqlite3")))
