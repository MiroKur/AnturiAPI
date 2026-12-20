"""Jokainen testi saa oman tyhjän SQLite-tiedoston."""

# unittest tekee vertailut, patch korvaa vain testin ajaksi valitun
# toiminnon ja ThreadPoolExecutor jäljittelee useita samanaikaisia lähettäjiä.
import sqlite3
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError

import database
from main import app, luo_sovellus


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
        with patch("routers.mittaukset.nyt", return_value=datetime(2026, 3, 1, 10, tzinfo=UTC)):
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
        with self.api.app_state["engine"].begin() as db:
            db.exec_driver_sql("""CREATE TRIGGER keskeyta BEFORE INSERT ON tilamuutokset
                          BEGIN SELECT RAISE(ABORT, 'testivirhe'); END""")
        with self.assertLogs(level="ERROR"):
            vastaus = self.api.put("/anturit/32/tila", json={"tila": "virhe"})
        self.assertEqual(vastaus.status_code, 500)
        self.assertNotIn("testivirhe", vastaus.text)
        self.assertEqual(self.api.get("/anturit/32").json()["tila"], "normaali")

    # Korvataan yhteyden avaus tarkoituksella virheellä. Näin 503 voidaan testata rikkomatta
    # oikeaa tietokantaa.
    def test_tietokanta_ei_ole_kaytettavissa(self):
        with (
            patch("sqlite3.dbapi2.connect", side_effect=sqlite3.OperationalError("testivirhe")),
            self.assertLogs(level="ERROR"),
        ):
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
        self.api.post("/anturit/32/virheet", json={"tila": "virhe"})
        historia = self.api.get("/virheet").json()
        self.assertEqual(len(historia), 1)
        with TestClient(luo_sovellus()) as toinen:
            self.assertEqual(toinen.get("/anturit/32").json()["tila"], "virhe")
            self.assertEqual(toinen.get("/virheet").json(), historia)
            self.assertEqual(toinen.get("/anturit/32").json()["mittaukset"], [mittaus])

    # Tarkistetaan Swagger-sivun lisäksi OpenAPI-kuvaus. Pelkkä sivun avautuminen ei vielä
    # osoita, että viestimallit on määritelty.
    def test_dokumentaatio(self):
        self.assertIn("SwaggerUIBundle", self.api.get("/docs").text)
        kuvaus = self.api.get("/openapi.json").json()
        polut = kuvaus["paths"]

        def tarkista_malli(viesti):
            # Listavastauksessa malliviite on alkion kohdalla. Pelkkä tyhjä
            # schema ei kerro Swaggerin käyttäjälle viestin kenttiä.
            rakenne = viesti["content"]["application/json"]["schema"]
            if rakenne.get("type") == "array":
                rakenne = rakenne["items"]
            nimi = rakenne["$ref"].removeprefix("#/components/schemas/")
            self.assertTrue(kuvaus["components"]["schemas"][nimi]["properties"])

        self.assertEqual(sum(len(metodit) for metodit in polut.values()), 14)
        for metodit in polut.values():
            for metodi, tiedot in metodit.items():
                self.assertTrue(tiedot["summary"])
                self.assertTrue(tiedot["description"])
                for parametri in tiedot.get("parameters", []):
                    self.assertTrue(parametri["description"])
                self.assertTrue({"422", "500", "503"} <= tiedot["responses"].keys())
                if metodi in ("post", "put"):
                    tarkista_malli(tiedot["requestBody"])
                for vastaus in tiedot["responses"].values():
                    tarkista_malli(vastaus)

    # Jokainen kirjoitusreitti sallii vain sille tarkoitetut kentät.
    # Hylättyjä arvoja tai ylimääräisten kenttien nimiä ei heijasteta asiakkaalle.
    def test_ylimaaraiset_kentat(self):
        for metodi, polku, runko in [
            ("POST", "/anturit", {"id": 33, "lohko": "A", "tila": "virhe"}),
            ("PUT", "/anturit/32/tila", {"tila": "virhe", "lohko": "B"}),
            ("PUT", "/anturit/32/lohko", {"lohko": "C", "id": 3}),
            ("POST", "/anturit/32/virheet", {"tila": "virhe", "syy": "salainen"}),
            ("POST", "/anturit/32/mittaukset", {"lampotila": 0, "aika": "salainen"}),
        ]:
            with self.subTest(polku=polku):
                vastaus = self.api.request(metodi, polku, json=runko)
                self.assertEqual(vastaus.status_code, 422)
                self.assertEqual(vastaus.json(), {"detail": "JSON sisältää ylimääräisen kentän."})
        self.assertEqual(self.api.get("/anturit").json(), [{**self.anturi, "tila": "normaali"}])
        self.assertEqual(self.mittaukset(), [])
        self.assertEqual(self.api.get("/virheet").json(), [])

    # Query- ja polkuarvot ovat aluksi merkkijonoja. Virheellinen suodatin
    # ei saa vahingossa laajentaa hakua tai palauttaa eri anturin tietoja.
    def test_polku_ja_kysely(self):
        for polku in [
            "/anturit/1.0",
            "/anturit/0",
            "/anturit/9223372036854775808",
            "/lohkot/A%20B/anturit",
            "/anturit?tila=vika",
            "/anturit?tila=virhe&tila=normaali",
            "/anturit/32?alk=2026",
            "/virheet?anturi_id=32&anturi_id=1",
            "/virheet?anturi_id=32.0",
            "/anturit/32/tilamuutokset?raja=10",
        ]:
            with self.subTest(polku=polku):
                self.assertEqual(self.api.get(polku).status_code, 422)

    def test_ajan_muoto_ja_rajat(self):
        # Unix-aika, mahdoton päiväys, liika tarkkuus sekä vuodenvaihteen
        # UTC-ylivuoto pitää hylätä molemmissa aikahauissa.
        for aika in [
            "123",
            "2026-02-29T00:00:00Z",
            "2026-01-01T10:00:00.1234567Z",
            "0001-01-01T00:00:00+02:00",
            "9999-12-31T23:59:59-01:00",
        ]:
            for polku in ["/virheet", "/anturit/32"]:
                with self.subTest(aika=aika, polku=polku):
                    vastaus = self.api.get(polku, params={"alku": aika})
                    self.assertEqual(vastaus.status_code, 422)

    def test_virheellinen_json_ja_tila(self):
        # Lähetetään rikkinäinen JSON suoraan tavuina, koska json-parametri
        # muodostaisi automaattisesti kelvollisen viestin.
        vastaus = self.api.post(
            "/anturit", content=b'{"id":', headers={"Content-Type": "application/json"}
        )
        self.assertEqual(vastaus.status_code, 422)
        self.assertIn("JSON", vastaus.json()["detail"])
        tila = self.api.put("/anturit/32/tila", json={"tila": "epaselva"})
        self.assertEqual(tila.status_code, 422)
        self.assertIn("Sallitut tilat", tila.json()["detail"])
        self.assertEqual(self.api.get("/anturit/32/tilamuutokset").json(), [])

    def test_uusi_vika_palautuksen_jalkeen(self):
        # Saman ilmoituksen uusinta ja uusi vika erotetaan palautuksen avulla.
        for _ in range(2):
            for tila in ["virhe", "virhe", "normaali", "normaali"]:
                vastaus = self.api.put("/anturit/32/tila", json={"tila": tila})
                self.assertEqual(vastaus.json()["tila"], tila)
        historia = self.api.get("/anturit/32/tilamuutokset").json()
        self.assertEqual(len(historia), 4)
        self.assertEqual(self.api.get("/virheet").json(), historia[::2])
        self.assertEqual(self.api.get("/anturit?tila=virhe").json(), [])
        hetki = historia[2]["aika"]
        self.assertTrue(hetki.endswith("Z"))
        rajat = {"anturi_id": 32, "alku": hetki, "loppu": hetki}
        self.assertEqual(self.api.get("/virheet", params=rajat).json(), [historia[2]])

    def test_sama_aika_ja_poistettu_tunnus(self):
        # Pakotetaan tasatilanne. Molempien hakujen pitää valita suurempi id.
        with patch("routers.mittaukset.nyt", return_value=datetime(2026, 3, 1, 10, tzinfo=UTC)):
            vanha = self.mittaa(2)
            uusi = self.mittaa(2)
        self.assertEqual(self.mittaukset(), [uusi, vanha])
        lohko = self.api.get("/lohkot/A13_13/anturit").json()
        self.assertEqual(lohko[0]["viimeisin_mittaus"], uusi)
        self.api.delete(f"/mittaukset/{uusi['id']}")
        self.assertGreater(self.mittaa(3)["id"], uusi["id"])

    def test_viiteavaimet(self):
        # Ohitetaan reitin 404-tarkistus, jotta nähdään, torjuuko myös
        # tietokanta itsenäisesti viittauksen puuttuvaan laitteeseen.
        with self.assertRaises(IntegrityError), self.api.app_state["engine"].begin() as db:
            db.exec_driver_sql(
                "INSERT INTO mittaukset (anturi_id, lampotila, aika) VALUES (?, ?, ?)",
                (999, 1, datetime.now(UTC).isoformat()),
            )

    def test_sisainen_virhe(self):
        # TestClient välittää normaalisti ohjelmavirheen testille. Tässä
        # halutaan tarkastaa sen sijaan asiakkaalle lähtevä 500-vastaus.
        with (
            TestClient(app, raise_server_exceptions=False) as api,
            patch("routers.anturit.hae_anturi", side_effect=RuntimeError("/salainen/polku")),
        ):
            vastaus = api.get("/anturit/32")
        self.assertEqual(vastaus.status_code, 500)
        self.assertEqual(vastaus.json(), {"detail": "Palvelimen sisäinen virhe."})
