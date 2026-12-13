"""Jokainen testi saa oman tyhjän SQLite-tiedoston."""

import sqlite3
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient

import database
from main import app


# unittest tunnistaa test_-alkuiset metodit. Yksi testi kuvaa yhtä sääntöä, jotta virheestä
# näkee, mikä toiminto muuttui.
class AnturiTestit(unittest.TestCase):
    # Ennen jokaista testiä patch vaihtaa tietokantapolun väliaikaiseksi. enterContext palauttaa
    # asetukset ja sulkee TestClientin automaattisesti testin lopussa.
    def setUp(self):
        kansio = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.object(database, "TIETOKANTA", Path(kansio) / "testi.sqlite3"))
        # TestClient käynnistää lifespan-alustuksen ja kutsuu oikeita reittejä ilman erillistä
        # verkkopalvelinta.
        self.api = self.enterContext(TestClient(app))
        self.anturi = {"id": 32, "lohko": "A13_13"}
        vastaus = self.api.post("/anturit", json=self.anturi)
        self.assertEqual(vastaus.status_code, 201)
        self.assertEqual(vastaus.json(), {**self.anturi, "tila": "normaali"})

    # Onnistuneiden mittausten yhteinen apuri tarkistaa myös 201-koodin ja antaa testille
    # palvelimen luoman tunnuksen ja ajan.
    def mittaa(self, arvo):
        vastaus = self.api.post("/anturit/32/mittaukset", json={"lampotila": arvo})
        self.assertEqual(vastaus.status_code, 201, vastaus.text)
        return vastaus.json()

    # Kaksi tähteä kokoaa nimetyt aikarajat sanakirjaksi. Asiakas muuntaa sen URL-osoitteen
    # kyselyparametreiksi.
    def mittaukset(self, **rajat):
        vastaus = self.api.get("/anturit/32", params=rajat)
        self.assertEqual(vastaus.status_code, 200, vastaus.text)
        return vastaus.json()["mittaukset"]

    # Testataan käytössä oleva tunnus ja kenttien rajat. Lopun lukumäärä paljastaa, jos
    # virheellinen lisäys pääsi kantaan.
    def test_tunnus_ja_lohko(self):
        self.assertEqual(self.api.post("/anturit", json=self.anturi).status_code, 409)
        for tunnus, lohko in [(0, "A"), (True, "B"), (2**63, "C"), (3, ""), (4, "A/B")]:
            vastaus = self.api.post("/anturit", json={"id": tunnus, "lohko": lohko})
            self.assertEqual(vastaus.status_code, 422)
        self.assertEqual(len(self.api.get("/anturit").json()), 1)

    # Mukana on myös laite ilman mittausta. Näin testi huomaa, jos LEFT JOIN vaihdetaan
    # vahingossa sisäliitokseksi.
    def test_lohko_ja_siirto(self):
        self.api.post("/anturit", json={"id": 33, "lohko": "A13_13"})
        self.mittaa(-3.2)
        uusin = self.mittaa(0)
        rivit = self.api.get("/lohkot/A13_13/anturit").json()
        self.assertEqual(rivit[0]["viimeisin_mittaus"], uusin)
        self.assertIsNone(rivit[1]["viimeisin_mittaus"])
        self.assertEqual(self.api.put("/anturit/32/lohko", json={"lohko": "B1_2"}).status_code, 200)
        self.assertEqual(self.api.get("/lohkot/B1_2/anturit").json(), [rivit[0]])
        self.assertEqual(self.api.get("/lohkot/A13_13/anturit").json(), [rivit[1]])
        self.assertEqual(self.api.get("/anturit/32").json()["lohko"], "B1_2")

    # 12 arvoa ylittää oletusrajan. Leikkaus [::-1] kääntää odotetut arvot uusimmasta
    # vanhimpaan.
    def test_kymmenen_uusinta_ja_aikavali(self):
        kaikki = [self.mittaa(i + 0.1) for i in range(12)]
        self.assertEqual(self.mittaukset(), kaikki[::-1][:10])
        self.assertEqual(self.mittaukset(alku=kaikki[0]["aika"]), kaikki[::-1])
        self.assertEqual(self.mittaukset(loppu=kaikki[2]["aika"]), kaikki[2::-1])
        self.assertEqual(
            self.mittaukset(alku=kaikki[3]["aika"], loppu=kaikki[6]["aika"]), kaikki[6:2:-1]
        )

    # Vakioaika tekee kokeesta toistettavan. Samasta hetkestä käytetään kahta eri
    # aikavyöhykemerkintää.
    def test_aikavyohyke(self):
        with patch("routers.mittaukset.aikaleima", return_value="2026-03-01T10:00:00.000000+00:00"):
            mittaus = self.mittaa(1.0)
        self.assertEqual(
            self.mittaukset(alku="2026-03-01T12:00:00+02:00", loppu="2026-03-01T10:00:00Z"),
            [mittaus],
        )
        self.assertEqual(self.mittaukset(alku="2026-03-01T10:00:00.000001Z"), [])

    # Sekä mittausten että graafin pitää noudattaa rajaus.py:n samoja tarkistuksia.
    def test_virheelliset_ajat(self):
        for rajat in [
            {"alku": "eilen"},
            {"loppu": "2026-03-01T10:00:00"},
            {"alku": "2026-03-02T00:00:00Z", "loppu": "2026-03-01T00:00:00Z"},
        ]:
            for polku in ["/anturit/32", "/virheet"]:
                self.assertEqual(self.api.get(polku, params=rajat).status_code, 422)

    # Toinen poisto ei saa osua vanhempaan mittaukseen. Sen pitää näkyä uudelleen lohkon
    # uusimpana arvona.
    def test_mittauksen_poisto(self):
        vanha = self.mittaa(5.1)
        uusi = self.mittaa(6.7)
        polku = f"/mittaukset/{uusi['id']}"
        self.assertEqual(self.api.delete(polku).json(), uusi)
        self.assertEqual(self.api.delete(polku).status_code, 404)
        self.assertEqual(self.mittaukset(), [vanha])
        self.assertEqual(
            self.api.get("/lohkot/A13_13/anturit").json()[0]["viimeisin_mittaus"], vanha
        )

    # Käydään läpi vian koko elinkaari. Tarkistetaan myös, ettei estetty mittaus tallentunut
    # virhevastauksesta huolimatta.
    def test_virhetila_ja_palautus(self):
        self.assertEqual(self.api.get("/anturit/32/tilamuutokset").json(), [])
        virhe = {"tila": "virhe"}
        normaali = {"tila": "normaali"}
        self.api.post("/anturit/32/virheet", json=virhe)
        self.assertEqual(self.api.post("/anturit/32/virheet", json=normaali).status_code, 422)
        self.assertEqual(
            self.api.post("/anturit/32/mittaukset", json={"lampotila": 20.1}).status_code, 409
        )
        self.assertEqual(self.mittaukset(), [])
        self.assertEqual(self.api.get("/anturit?tila=virhe").json(), [{**self.anturi, **virhe}])
        self.assertEqual(self.api.get("/anturit?tila=normaali").json(), [])
        self.api.put("/anturit/32/tila", json=normaali)
        self.mittaa(20.1)
        historia = self.api.get("/anturit/32/tilamuutokset").json()
        self.assertEqual([r["uusi_tila"] for r in historia], ["virhe", "normaali"])
        self.assertEqual([r["vanha_tila"] for r in historia], ["normaali", "virhe"])
        self.assertEqual(self.api.get("/virheet").json(), [historia[0]])

    # Kahden laitteen avulla erotetaan koko hallin tapahtumat yksittäisen anturin tuloksista.
    def test_graafin_rajaukset(self):
        self.api.post("/anturit", json={"id": 1, "lohko": "A"})
        for tunnus in [32, 1]:
            self.api.put(f"/anturit/{tunnus}/tila", json={"tila": "virhe"})
        rivit = self.api.get("/virheet").json()
        self.assertEqual([r["anturi_id"] for r in rivit], [32, 1])
        self.assertEqual(self.api.get("/virheet?anturi_id=32").json(), [rivit[0]])
        self.assertEqual(
            self.api.get("/virheet", params={"alku": rivit[1]["aika"]}).json(), [rivit[1]]
        )

    # Työntekijäsäikeet lähettävät kahdeksan ilmoitusta. Kaikki voivat onnistua, mutta siirtymiä
    # saa syntyä vain yksi.
    def test_samanaikaiset_ilmoitukset(self):
        def ilmoita(_):
            return self.api.post("/anturit/32/virheet", json={"tila": "virhe"}).status_code

        with ThreadPoolExecutor(max_workers=4) as suorittaja:
            self.assertEqual(list(suorittaja.map(ilmoita, range(8))), [200] * 8)
        self.assertEqual(len(self.api.get("/virheet").json()), 1)

    # Väliaikainen liipaisin keskeyttää toisen SQL-kirjoituksen. Lopun GET todistaa, peruuntuiko
    # ensimmäinen päivitys.
    def test_epaonnistunut_historiakirjaus_peruu_tilanvaihdon(self):
        with database.yhteys(kirjoitus=True) as db:
            db.execute("""CREATE TRIGGER keskeyta BEFORE INSERT ON tilamuutokset
                          BEGIN SELECT RAISE(ABORT, 'testivirhe'); END""")
        with self.assertLogs(level="ERROR"):
            vastaus = self.api.put("/anturit/32/tila", json={"tila": "virhe"})
        self.assertEqual(vastaus.status_code, 500)
        self.assertNotIn("testivirhe", vastaus.text)
        self.assertEqual(self.api.get("/anturit/32").json()["tila"], "normaali")

    # Korvataan yhteyden avaus tarkoituksella virheellä. Näin 503 voidaan testata rikkomatta
    # oikeaa tietokantaa.
    def test_tietokanta_ei_ole_kaytettavissa(self):
        with patch("database.sqlite3.connect", side_effect=sqlite3.OperationalError("testivirhe")):
            with self.assertLogs(level="ERROR"):
                vastaus = self.api.get("/anturit")
        self.assertEqual(vastaus.status_code, 503)
        self.assertIsInstance(vastaus.json()["detail"], str)

    # Tarkistetaan tarkkuus, tietotyyppi ja alaraja. Virheelliset syötteet eivät saa tuottaa
    # mittausrivejä.
    def test_mittausten_validointi(self):
        for arvo in [22.12, -273.2, "21.4", True, None, 1.000000001]:
            vastaus = self.api.post("/anturit/32/mittaukset", json={"lampotila": arvo})
            self.assertEqual(vastaus.status_code, 422, vastaus.text)
            self.assertIsInstance(vastaus.json()["detail"], str)
        self.assertEqual(self.mittaukset(), [])
        self.mittaa(-273.1)

    # setUp loi vain anturin 32. Tunnus 2 on siksi varmasti tuntematon kaikissa näissä
    # pyynnöissä.
    def test_tuntematon_anturi(self):
        for vastaus in [
            self.api.get("/anturit/2"),
            self.api.get("/anturit/2/tilamuutokset"),
            self.api.get("/virheet?anturi_id=2"),
            self.api.post("/anturit/2/mittaukset", json={"lampotila": 15.0}),
            self.api.post("/anturit/2/virheet", json={"tila": "virhe"}),
            self.api.put("/anturit/2/lohko", json={"lohko": "A"}),
            self.api.put("/anturit/2/tila", json={"tila": "virhe"}),
        ]:
            self.assertEqual(vastaus.status_code, 404)

    # Uusi TestClient suorittaa käynnistyksen uudelleen samalla tiedostolla. Alustus ei saa
    # pyyhkiä aiempia tuloksia.
    def test_tietojen_sailyminen(self):
        mittaus = self.mittaa(21.3)
        with TestClient(app) as toinen:
            self.assertEqual(toinen.get("/anturit/32").json()["mittaukset"], [mittaus])

    # Tarkistetaan Swagger-sivun lisäksi OpenAPI-kuvaus. Pelkkä sivun avautuminen ei vielä
    # osoita, että viestimallit on määritelty.
    def test_dokumentaatio(self):
        self.assertIn("SwaggerUIBundle", self.api.get("/docs").text)
        polut = self.api.get("/openapi.json").json()["paths"]
        for metodit in polut.values():
            for metodi, tiedot in metodit.items():
                if metodi in ("post", "put"):
                    self.assertIn("schema", tiedot["requestBody"]["content"]["application/json"])
                for vastaus in tiedot["responses"].values():
                    self.assertIn("schema", vastaus["content"]["application/json"])
