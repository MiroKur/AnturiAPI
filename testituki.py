"""Lohko-, tila- ja valvontatestien yhteinen eristetty FastAPI-sovellus."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient

import database
from main import luo_sovellus
from models import Anturi


class RajapintaKoe(TestCase):
    def setUp(self):
        # enterContext purkaa resurssit käänteisessä järjestyksessä.
        # Taustatehtävä pysähtyy ennen väliaikaishakemiston poistumista.
        kansio = self.enterContext(TemporaryDirectory())
        self.polku = Path(kansio) / "testi.sqlite3"
        self.enterContext(patch.object(database, "TIETOKANTA", self.polku))
        self.api = self.enterContext(TestClient(luo_sovellus()))
        self.engine = self.api.app_state["engine"]

    def lisaa(self, tunnus=32, lohko="A"):
        """Rekisteröi normaali laite. Epäonnistuminen pysäyttää testin heti."""
        vastaus = self.api.post("/anturit", json={"id": tunnus, "lohko": lohko})
        self.assertEqual(vastaus.status_code, 201, vastaus.text)

    def lue(self, tunnus=32):
        """Avaa uusi istunto, jotta tarkistus lukee pysyvän tilan levyltä."""
        with database.transaktio(self.engine, kirjoitus=False) as db:
            return db.get(Anturi, tunnus)
