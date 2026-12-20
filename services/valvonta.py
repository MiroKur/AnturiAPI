"""Lifespan käynnistää yhden silmukan. Varsinainen SQLite-työ tapahtuu säikeessä."""

import asyncio
import logging
from datetime import datetime, timedelta

from sqlalchemy import Engine, or_
from sqlalchemy.exc import SQLAlchemyError
from sqlmodel import select

import config
from database import transaktio
from enums import Lahde, Tila
from models import Anturi, nyt
from services.tilat import aseta_tila

loki = logging.getLogger(__name__)


def tarkista(engine: Engine, hetki: datetime | None = None) -> int:
    """Palauta havaittujen katkojen määrä. Testi voi antaa oman havaintohetkensä."""
    # Uusi istunto syntyy ja sulkeutuu tässä työntekijäsäikeessä.
    # Hae ehdokkaat vasta kirjoituslukon alla. Jos mittaus sai vuoron
    # ensin, sen päivittämä yhteysaika on jo mukana alla olevassa haussa.
    with transaktio(engine, kirjoitus=True) as db:
        havainto = hetki or nyt()
        raja = havainto - timedelta(seconds=config.VIKAKYNNYS)
        # Kahdesta ajasta myöhempi on vähintään 300 s vanha vain, jos
        # molemmat ovat. NULL tarkoittaa, ettei mittauksia ole vielä saatu.
        haku = select(Anturi).where(
            Anturi.tila == Tila.NORMAALI,
            Anturi.valvonta_alkanut <= raja,
            or_(Anturi.viimeisin_yhteys.is_(None), Anturi.viimeisin_yhteys <= raja),
        )
        hiljaiset = db.exec(haku).all()
        for anturi in hiljaiset:
            # Sama palvelu kuin hallinnassa. Aika on havainnon hetki,
            # koska katkon tarkkaa alkuhetkeä tai fyysistä syytä ei tunneta.
            aseta_tila(db, anturi, Tila.VIRHE, Lahde.VALVONTA, havainto)
        return len(hiljaiset)


async def valvo(engine: Engine) -> None:
    """Tarkista myös heti käynnistyksessä. Seisokki ei nollaa valvontaa."""
    silmukka = asyncio.get_running_loop()
    while True:
        # run_in_executor siirtää tarkistuksen oletussäiepooliin, jotta
        # SQLite-lukon odotus ei pysäytä tapahtumasilmukkaa.
        tyo = silmukka.run_in_executor(None, tarkista, engine)
        try:
            # shield estää valvonnan peruutusta peruuttamasta työn tulosta.
            # Näin voimme edelleen odottaa jo käynnissä olevaa säiettä.
            await asyncio.shield(tyo)
        except asyncio.CancelledError:
            try:
                # Anna transaktion päättyä ennen kuin lifespan vapauttaa yhteydet.
                await tyo
            except SQLAlchemyError:
                loki.exception("Viimeinen valvontakierros epäonnistui sammutuksessa")
            raise
        except SQLAlchemyError:
            # Transaktio on jo peruttu. Myös virheen jälkeen odotetaan
            # tarkistusväli, jotta lukittu kanta ei synnytä kiireistä silmukkaa.
            loki.exception("Valvontakierros epäonnistui, yritetään seuraavalla kierroksella")
        await asyncio.sleep(config.TARKISTUSVALI)
