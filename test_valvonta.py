"""Valvonnan rajat testataan antamalla havaintohetki suoraan tarkistukselle."""

import asyncio
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.exc import OperationalError

import config
import database
from main import lifespan, luo_sovellus
from models import Anturi, Mittaus
from services.valvonta import tarkista
from testituki import RajapintaKoe


class ValvontaTestit(RajapintaKoe):
    def test_kynnys(self):
        # Oma lähtötilanne kullekin rajalle. Aiemmat laitteet siirretään
        # huoltoon, joten ne eivät voi aiheuttaa myöhemmän kokeen hälytystä.
        for i, sekunnit in enumerate([299, 300, 301], start=1):
            with self.subTest(sekunnit=sekunnit):
                self.lisaa(i)
                a = self.lue(i)
                self.assertIsNone(a.viimeisin_yhteys)
                self.assertEqual(a.luotu, a.valvonta_alkanut)
                self.assertEqual(a.luotu.tzinfo, UTC)
                hetki = a.valvonta_alkanut + timedelta(seconds=sekunnit)
                self.assertEqual(tarkista(self.engine, hetki), int(sekunnit >= 300))
                self.assertEqual(tarkista(self.engine, hetki), 0)
                tapahtumat = self.api.get("/virheet", params={"anturi_id": i}).json()
                if sekunnit < 300:
                    self.assertEqual(tapahtumat, [])
                else:
                    self.assertEqual(len(tapahtumat), 1)
                    self.assertEqual(
                        tapahtumat[0]["aika"], hetki.isoformat().replace("+00:00", "Z")
                    )
                    self.assertEqual(
                        (tapahtumat[0]["lahde"], tapahtumat[0]["syy"]), ("valvonta", "yhteyskatko")
                    )
                    # Myöhäinen havainto ei palauta laitetta eikä muuta vian syytä.
                    self.assertEqual(
                        self.api.post(
                            f"/anturit/{i}/mittaukset", json={"lampotila": 20}
                        ).status_code,
                        409,
                    )
                    self.api.post(f"/anturit/{i}/virheet", json={"tila": "virhe"})
                    self.assertEqual(self.api.get(f"/anturit/{i}/tilamuutokset").json(), tapahtumat)
                self.api.put(f"/anturit/{i}/tila", json={"tila": "huolto"})

    def test_tuore_mittaus_ja_poisto(self):
        self.lisaa()
        alku = self.lue().valvonta_alkanut
        tuore = alku + timedelta(seconds=299)
        with patch("routers.mittaukset.nyt", return_value=tuore):
            m = self.api.post("/anturit/32/mittaukset", json={"lampotila": 0}).json()
        self.assertEqual(self.lue().viimeisin_yhteys, tuore)
        self.assertEqual(tarkista(self.engine, alku + timedelta(seconds=300)), 0)
        self.api.delete(f"/mittaukset/{m['id']}")
        self.assertEqual(self.lue().viimeisin_yhteys, tuore)
        self.assertEqual(tarkista(self.engine, tuore + timedelta(seconds=299)), 0)
        self.assertEqual(tarkista(self.engine, tuore + timedelta(seconds=300)), 1)

    def test_huolto_ja_poissa_kaytosta(self):
        for i, tila in enumerate(["huolto", "pois_kaytosta"], start=1):
            self.lisaa(i)
            self.api.put(f"/anturit/{i}/tila", json={"tila": tila})
        self.assertEqual(tarkista(self.engine, self.lue(2).luotu + timedelta(days=5)), 0)
        self.assertEqual(self.api.get("/virheet").json(), [])

    def test_palautus_ja_uudelleenkaynnistys(self):
        self.lisaa()
        self.api.post("/anturit/32/mittaukset", json={"lampotila": 0})
        yhteys = self.lue().viimeisin_yhteys
        self.assertEqual(tarkista(self.engine, yhteys + timedelta(seconds=300)), 1)
        palautus = yhteys + timedelta(seconds=400)
        with patch("routers.tilat.nyt", return_value=palautus):
            self.api.put("/anturit/32/tila", json={"tila": "normaali"})
        self.api.put("/anturit/32/tila", json={"tila": "normaali"})
        # Uusi lifespan lukee saman tiedoston. Aito palautus aloitti jakson,
        # uusittu PUT ja palvelimen käynnistys eivät saa vaihtaa aikaa.
        with TestClient(luo_sovellus()) as toinen:
            self.assertEqual(self.lue().valvonta_alkanut, palautus)
            self.assertEqual(self.lue().viimeisin_yhteys, yhteys)
            self.assertEqual(
                tarkista(toinen.app_state["engine"], palautus + timedelta(seconds=299)), 0
            )
            self.assertEqual(
                tarkista(toinen.app_state["engine"], palautus + timedelta(seconds=300)), 1
            )
            self.assertEqual(len(toinen.get("/virheet").json()), 2)

    def test_valvonta_odottaa_mittausta(self):
        self.lisaa()
        hetki = self.lue().luotu + timedelta(seconds=300)
        odottaa = threading.Event()
        with ThreadPoolExecutor(max_workers=1) as pool:
            with database.transaktio(self.engine, kirjoitus=True) as db:
                # Uusi yhteys odottaa SQLiten kirjoituslukkoa. Kuuntelija
                # osoittaa, että valvonta todella ehti yrittää ennen commitia.
                @event.listens_for(self.engine, "before_cursor_execute")
                def havaitse_lukko(conn, cursor, statement, parameters, context, executemany):
                    if statement == "BEGIN IMMEDIATE":
                        odottaa.set()

                tyo = pool.submit(tarkista, self.engine, hetki)
                self.assertTrue(odottaa.wait(3))
                db.get(Anturi, 32).viimeisin_yhteys = hetki
                db.add(Mittaus(anturi_id=32, lampotila=1, aika=hetki))
            self.assertEqual(tyo.result(timeout=5), 0)
        self.assertEqual(self.api.get("/virheet").json(), [])


class ElinkaariTestit(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        # Näissä testeissä käytetään aitoa elinkaarta ilman HTTP-kutsuja.
        kansio = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.object(database, "TIETOKANTA", Path(kansio) / "koe.sqlite3"))

    async def test_peruutus_odottaa_keskeneraista_tyota(self):
        silmukka = asyncio.get_running_loop()
        alkanut = asyncio.Event()
        vapaa = threading.Event()
        valmis = threading.Event()

        def kesken(engine):
            # Säie ilmoittaa aloituksesta silmukalle ja odottaa testin lupaa.
            silmukka.call_soon_threadsafe(alkanut.set)
            if vapaa.wait(4):
                valmis.set()

        with patch("services.valvonta.tarkista", side_effect=kesken) as koe:
            elinkaari = lifespan(luo_sovellus())
            tila = await elinkaari.__aenter__()
            await asyncio.wait_for(alkanut.wait(), 3)
            tehtava = tila["valvonta"]
            sulku = asyncio.create_task(elinkaari.__aexit__(None, None, None))
            try:
                # Anna tapahtumasilmukan välittää peruutus taustatehtävälle.
                await asyncio.sleep(0)
                await asyncio.sleep(0)
                self.assertTrue(tehtava.cancelling())
                self.assertFalse(sulku.done())
            finally:
                vapaa.set()
                await asyncio.wait_for(sulku, 3)
            self.assertTrue(valmis.is_set())
            self.assertTrue(tehtava.cancelled())
            self.assertEqual(koe.call_count, 1)

    async def test_tilapainen_kantavirhe(self):
        # Käyttöjärjestelmien kellojen tarkkuus vaihtelee. Tarkistetaan
        # odotukselle annettu arvo ja tapahtumajärjestys kuluneen ajan sijaan.
        virhe = OperationalError("koe", {}, Exception("lukko"))
        tapahtumat = []
        valmis = asyncio.Event()

        def yrita(engine):
            if not tapahtumat:
                tapahtumat.append("virhe")
                raise virhe
            tulos = tarkista(engine)
            tapahtumat.append("onnistui")
            return tulos

        async def odota(sekunnit):
            if tapahtumat == ["virhe"]:
                self.assertEqual(sekunnit, config.TARKISTUSVALI)
                self.assertIs(loki.records[0].exc_info[1], virhe)
                tapahtumat.append("odotus")
                return
            # Toisen kierroksen jälkeen lifespan saa pysäyttää valvonnan.
            valmis.set()
            await asyncio.Future()

        with (
            patch.object(config, "TARKISTUSVALI", 37),
            patch("services.valvonta.tarkista", side_effect=yrita),
            patch("services.valvonta.asyncio.sleep", new=AsyncMock(side_effect=odota)),
            self.assertLogs("services.valvonta", level="ERROR") as loki,
        ):
            async with lifespan(luo_sovellus()):
                await asyncio.wait_for(valmis.wait(), 3)

        self.assertEqual(tapahtumat, ["virhe", "odotus", "onnistui"])
        self.assertEqual(len(loki.records), 1)
