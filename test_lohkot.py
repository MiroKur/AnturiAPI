"""Lohkon elinkaari käyttäjän pyyntöinä, myös kilpailevien kirjoitusten aikana."""

from concurrent.futures import ThreadPoolExecutor

from testituki import RajapintaKoe


class LohkoTestit(RajapintaKoe):
    def test_ensimmainen_anturi(self):
        runko = {"tunniste": "A13_13", "ensimmainen_anturi": {"id": 32}}
        self.assertEqual(self.api.get("/lohkot").json(), [])
        for sisalto in [
            {"tunniste": "A"},
            {**runko, "ensimmainen_anturi": {"id": 32, "tila": "virhe"}},
        ]:
            self.assertEqual(self.api.post("/lohkot", json=sisalto).status_code, 422)
        vastaus = self.api.post("/lohkot", json=runko)
        self.assertEqual(vastaus.status_code, 201)
        self.assertEqual(vastaus.json(), {"tunniste": "A13_13"})
        self.assertEqual(self.api.get("/lohkot/A13_13").json(), vastaus.json())
        self.assertEqual(
            self.api.get("/lohkot/A13_13/anturit").json(),
            [{"id": 32, "tila": "normaali", "viimeisin_mittaus": None}],
        )
        # Tarkistetaan erikseen varattu laite ja varattu lohkotunniste.
        for muutos in [{"tunniste": "B"}, {"ensimmainen_anturi": {"id": 33}}]:
            self.assertEqual(self.api.post("/lohkot", json={**runko, **muutos}).status_code, 409)
        self.assertEqual(self.api.get("/lohkot").json(), [vastaus.json()])
        self.assertEqual(self.api.get("/anturit/33").status_code, 404)

    def test_siirrot(self):
        self.lisaa()
        self.lisaa(33)
        self.api.post("/anturit/32/mittaukset", json={"lampotila": 0})
        self.api.post("/anturit/32/virheet", json={"tila": "virhe"})
        laite = self.lue()
        tiedot = self.api.get("/anturit/32").json()
        historia = self.api.get("/anturit/32/tilamuutokset").json()
        self.assertTrue(historia)
        # Ensimmäinen siirto luo kohteen, toinen on saman pyynnön uusinta.
        for _ in range(2):
            self.assertEqual(
                self.api.put("/anturit/32/lohko", json={"lohko": "B"}).status_code, 200
            )
            self.assertEqual(self.api.get("/lohkot/A").status_code, 200)
        self.assertEqual(self.api.put("/anturit/33/lohko", json={"lohko": "B"}).status_code, 200)
        self.assertEqual(self.api.get("/lohkot/A").status_code, 404)
        self.assertEqual(self.api.get("/lohkot/A/anturit").json(), [])
        self.assertEqual(self.api.get("/anturit/32").json(), {**tiedot, "lohko": "B"})
        self.assertEqual(self.api.get("/anturit/32/tilamuutokset").json(), historia)
        self.assertEqual(self.lue().valvonta_alkanut, laite.valvonta_alkanut)
        self.assertEqual(self.lue().viimeisin_yhteys, laite.viimeisin_yhteys)

    def test_siirron_peruminen(self):
        self.lisaa()
        # Pakota virhe vasta siirron viimeisessä vaiheessa. Myös jo flushatut
        # uuden lohkon INSERT ja anturin UPDATE on peruttava.
        with self.engine.begin() as db:
            db.exec_driver_sql("""CREATE TRIGGER esto BEFORE DELETE ON lohkot
                                  BEGIN SELECT RAISE(ABORT, 'keskeytys'); END""")
        with self.assertLogs(level="ERROR"):
            vastaus = self.api.put("/anturit/32/lohko", json={"lohko": "B"})
        self.assertEqual(vastaus.status_code, 500)
        self.assertEqual(self.api.get("/lohkot").json(), [{"tunniste": "A"}])
        self.assertEqual(self.api.get("/anturit/32").json()["lohko"], "A")

    def test_rinnakkaiset_siirrot_ja_lisays(self):
        self.lisaa()
        self.lisaa(33)
        # Kilpaillaan sekä kohteen luonnista että viimeisen jäsenen siirrosta.
        # Lisäys voi ehtiä joko ennen vanhan lohkon poistoa tai sen jälkeen.
        with ThreadPoolExecutor(max_workers=3) as pool:
            siirrot = [
                pool.submit(self.api.put, f"/anturit/{i}/lohko", json={"lohko": "B"})
                for i in [32, 33]
            ]
            lisays = pool.submit(self.api.post, "/anturit", json={"id": 34, "lohko": "A"})
            self.assertEqual([s.result().status_code for s in siirrot], [200, 200])
            self.assertEqual(lisays.result().status_code, 201)
        self.assertEqual(self.api.get("/lohkot").json(), [{"tunniste": "A"}, {"tunniste": "B"}])
        for nimi, tunnukset in [("A", [34]), ("B", [32, 33])]:
            self.assertEqual(
                [a["id"] for a in self.api.get(f"/lohkot/{nimi}/anturit").json()], tunnukset
            )
