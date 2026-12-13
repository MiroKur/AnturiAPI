"""Tarkista tilakoneen kaikki 16 yhdistelmää HTTP-rajapinnan kautta."""

from itertools import product

from testituki import RajapintaKoe


class TilaTestit(RajapintaKoe):
    def test_siirtymat(self):
        # Odotukset kirjoitetaan vaatimuksesta erillään toteutuksen sanakirjasta.
        tilat = ["normaali", "virhe", "huolto", "pois_kaytosta"]
        kielletyt = {
            ("virhe", "pois_kaytosta"),
            ("huolto", "pois_kaytosta"),
            ("huolto", "virhe"),
            ("pois_kaytosta", "virhe"),
            ("pois_kaytosta", "huolto"),
        }
        for i, (alku, loppu) in enumerate(product(tilat, repeat=2), start=1):
            with self.subTest(alku=alku, loppu=loppu):
                self.lisaa(i)
                polku = f"/anturit/{i}/tila"
                historia = f"/anturit/{i}/tilamuutokset"
                self.assertEqual(self.api.get(historia).json(), [])
                self.assertEqual(self.api.put(polku, json={"tila": alku}).status_code, 200)
                ennen = self.api.get(historia).json()
                jakso = self.lue(i).valvonta_alkanut
                esto = (alku, loppu) in kielletyt
                vastaus = self.api.put(polku, json={"tila": loppu})
                self.assertEqual(vastaus.status_code, 409 if esto else 200)
                self.assertEqual(self.lue(i).tila, alku if esto else loppu)
                jalkeen = self.api.get(historia).json()
                if esto or alku == loppu:
                    self.assertEqual(jalkeen, ennen)
                    self.assertEqual(self.lue(i).valvonta_alkanut, jakso)
                else:
                    self.assertEqual(jalkeen[:-1], ennen)
                    rivi = jalkeen[-1]
                    self.assertEqual((rivi["vanha_tila"], rivi["uusi_tila"]), (alku, loppu))
                    self.assertEqual((rivi["lahde"], rivi["syy"]), ("hallinta", "tilanvaihto"))

    def test_estetyt_mittaukset(self):
        # Mikään poikkeustila ei saa hyväksyä mittausta tai siirtää kelloa.
        for i, tila in enumerate(["virhe", "huolto", "pois_kaytosta"], start=1):
            self.lisaa(i)
            self.api.put(f"/anturit/{i}/tila", json={"tila": tila})
            self.assertEqual(
                self.api.post(f"/anturit/{i}/mittaukset", json={"lampotila": 20}).status_code, 409
            )
            self.assertIsNone(self.lue(i).viimeisin_yhteys)
            self.assertEqual(self.api.get(f"/anturit/{i}").json()["mittaukset"], [])
            self.assertEqual(
                self.api.get("/anturit", params={"tila": tila}).json(),
                [{"id": i, "lohko": "A", "tila": tila}],
            )
            if tila != "virhe":
                self.assertEqual(
                    self.api.post(f"/anturit/{i}/virheet", json={"tila": "virhe"}).status_code, 409
                )

    def test_lahde_ja_syy(self):
        self.lisaa()
        for metodi, polku in [("POST", "virheet"), ("PUT", "tila")]:
            for kentta in ["syy", "lahde"]:
                # Asiakas ei valitse historiarivin alkuperää.
                r = self.api.request(
                    metodi, f"/anturit/32/{polku}", json={"tila": "virhe", kentta: "valvonta"}
                )
                self.assertEqual(r.status_code, 422)
        for _ in range(2):
            self.api.post("/anturit/32/virheet", json={"tila": "virhe"})
        rivit = self.api.get("/virheet").json()
        self.assertEqual(len(rivit), 1)
        self.assertEqual((rivit[0]["lahde"], rivit[0]["syy"]), ("anturi", "yleinen_virhe"))
        # Tarkistetaan myös SQLiten raaka teksti, jotta Enum-jäsenten
        # isokirjaimiset Python-nimet eivät vahingossa päädy sarakkeisiin.
        with self.engine.connect() as db:
            self.assertEqual(db.exec_driver_sql("SELECT tila FROM anturit").scalar(), "virhe")
            self.assertEqual(
                db.exec_driver_sql("SELECT lahde,syy FROM tilamuutokset").one(),
                ("anturi", "yleinen_virhe"),
            )

    def test_mittauksen_rollback_ja_aarellisyys(self):
        self.lisaa()
        for arvo in ["NaN", "Infinity", "-Infinity", "1e999"]:
            r = self.api.post(
                "/anturit/32/mittaukset",
                content='{"lampotila":' + arvo + "}",
                headers={"Content-Type": "application/json"},
            )
            self.assertEqual(r.status_code, 422)
        with self.engine.begin() as db:
            db.exec_driver_sql("""CREATE TRIGGER esto BEFORE INSERT ON mittaukset
                                  BEGIN SELECT RAISE(ABORT, 'keskeytys'); END""")
        with self.assertLogs(level="ERROR"):
            self.assertEqual(
                self.api.post("/anturit/32/mittaukset", json={"lampotila": 1}).status_code, 500
            )
        self.assertIsNone(self.lue().viimeisin_yhteys)
        self.assertEqual(self.api.get("/anturit/32").json()["mittaukset"], [])
