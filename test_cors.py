"""Selaimen CORS-esikyselyt ja varsinaisten vastausten otsikot."""

# patch.dict palauttaa ympäristön testin lopussa. Testi ei siis riipu siitä,
# onko kehittäjä sallinut omalla koneellaan jonkin originin.
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient

import database
from main import luo_sovellus


class CorsTestit(unittest.TestCase):
    def setUp(self):
        # Myös /anturit-haku kohdistuu aina erilliseen testitiedostoon.
        kansio = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.object(database, "TIETOKANTA", Path(kansio) / "cors.db"))
        self.origin = "http://localhost:3000"
        self.asetus = f"https://esimerkki.fi, {self.origin}"

    def asiakas(self, asetus):
        # Sovellus lukee asetuksen vain luotaessa. enterContext sulkee
        # asiakkaan automaattisesti, myös epäonnistuneen testin jälkeen.
        with patch.dict(os.environ, ANTURIAPI_CORS_ORIGINS=asetus):
            return self.enterContext(TestClient(luo_sovellus()))

    def esikysely(self, api, metodi="POST", otsikko="Content-Type"):
        # Näin selain kysyy palvelimelta luvan ennen JSON-pyyntöä.
        return api.options(
            "/anturit",
            headers={
                "Origin": self.origin,
                "Access-Control-Request-Method": metodi,
                "Access-Control-Request-Headers": otsikko,
            },
        )

    def test_sallittu_origin(self):
        api = self.asiakas(self.asetus)
        vastaus = self.esikysely(api)
        self.assertEqual(vastaus.status_code, 200)
        self.assertEqual(vastaus.headers["access-control-allow-origin"], self.origin)
        metodit = vastaus.headers["access-control-allow-methods"].split(", ")
        self.assertEqual(set(metodit), {"GET", "POST", "PUT", "DELETE"})
        self.assertNotIn("access-control-allow-credentials", vastaus.headers)
        haku = api.get("/anturit", headers={"Origin": self.origin})
        self.assertEqual(haku.headers["access-control-allow-origin"], self.origin)

    def test_oletus_ja_tuntematon_origin(self):
        for asetus in ["", "http://localhost:3001"]:
            api = self.asiakas(asetus)
            vastaus = self.esikysely(api)
            self.assertEqual(vastaus.status_code, 400)
            self.assertNotIn("access-control-allow-origin", vastaus.headers)
            # Tavallinen GET onnistuu silti. CORS ohjaa selaimen lukuoikeutta.
            haku = api.get("/anturit", headers={"Origin": self.origin})
            self.assertEqual(haku.status_code, 200)
            self.assertNotIn("access-control-allow-origin", haku.headers)

    def test_tarpeeton_metodi_tai_otsikko(self):
        api = self.asiakas(self.asetus)
        self.assertEqual(self.esikysely(api, metodi="PATCH").status_code, 400)
        self.assertEqual(self.esikysely(api, otsikko="X-Testi").status_code, 400)

    def test_virheellinen_asetus(self):
        # Erityisesti yksittäinen tähti ei saa avata rajapintaa kaikille origineille.
        for asetus in ["*", "null", self.origin + "/polku", "http://testi:70000"]:
            with self.subTest(asetus=asetus), self.assertRaises(ValueError):
                self.asiakas(asetus)

    def test_selaimet_ja_suora_kutsu(self):
        # Portti on osa originia. Näistä osoitteista vain nimetyt saavat
        # luvan, vaikka palvelimen nimi on kaikissa sama.
        api = self.asiakas("http://localhost:5173,http://localhost:3000")
        for portti in [5173, 3000, 5601]:
            self.origin = f"http://localhost:{portti}"
            for metodi in ["GET", "POST", "PUT", "DELETE"]:
                vastaus = self.esikysely(api, metodi=metodi)
                if portti == 5601:
                    self.assertEqual(vastaus.status_code, 400)
                    self.assertNotIn("access-control-allow-origin", vastaus.headers)
                else:
                    self.assertEqual(vastaus.status_code, 200)
                    self.assertEqual(vastaus.headers["access-control-allow-origin"], self.origin)
        # Esimerkiksi laite voi kutsua APIa lähettämättä Origin-otsikkoa.
        vastaus = api.post("/anturit", json={"id": 32, "lohko": "A"})
        self.assertEqual(vastaus.status_code, 201)
        self.assertNotIn("access-control-allow-origin", vastaus.headers)
