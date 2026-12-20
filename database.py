"""Yhteyksien asetukset ja yhteinen transaktioraja reiteille ja valvonnalle."""

from collections.abc import Generator, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from sqlalchemy import URL, Engine, event, inspect
from sqlalchemy.engine.interfaces import DBAPIConnection
from sqlalchemy.pool import ConnectionPoolEntry, NullPool
from sqlmodel import Session, SQLModel, create_engine

# Mallien tuonti rekisteröi myös muut taulut SQLModel.metadataan.
from models import Anturi

TIETOKANTA = Path(__file__).with_name("anturit.sqlite3")


def luo_engine(polku: Path) -> Engine:
    """Lifespan antaa tiedostopolun. Testeissä käytetään väliaikaista kantaa."""
    # FastAPI voi ajaa synkronisen riippuvuuden ja reitin eri säikeissä.
    # Samaa istuntoa käyttää vain yksi pyyntö, aina yksi työvaihe kerrallaan.
    engine = create_engine(
        URL.create("sqlite", database=str(polku)),
        # Windowsissa URI-tulkinta voi olla oletuksena pois käytöstä.
        # ATTACH tarvitsee sitä avatakseen varmistuksen vain lukuun (mode=ro).
        connect_args={"uri": True, "check_same_thread": False, "timeout": 5},
        poolclass=NullPool,
    )

    @event.listens_for(engine, "connect")
    def viiteavaimet(yhteys: DBAPIConnection, tiedot: ConnectionPoolEntry) -> None:
        # SQLite edellyttää asetusta jokaisessa fyysisessä yhteydessä.
        yhteys.execute("PRAGMA foreign_keys = ON")

    return engine


def alusta(engine: Engine) -> None:
    """Luo tyhjä kanta. Älä tee skeemamuutoksia olemassa olevaan kantaan."""
    with engine.begin() as yhteys:
        yhteys.exec_driver_sql("BEGIN IMMEDIATE")
        tarkistus = inspect(yhteys)
        nimet = set(tarkistus.get_table_names())
        taulut = SQLModel.metadata.tables
        if not nimet:
            SQLModel.metadata.create_all(yhteys)
            return
        # create_all ei muuta vanhoja sarakkeita. Sekamuotoinen kanta
        # johtaisi epäselviin virheisiin vasta ensimmäisen pyynnön aikana.
        if nimet != set(taulut) or any(
            {s["name"] for s in tarkistus.get_columns(nimi)} != set(taulu.columns.keys())
            for nimi, taulu in taulut.items()
        ):
            raise RuntimeError(
                "Tuntematon tai vanha tietokanta. Tarkista readme.md ja migraatio.py."
            )


@contextmanager
def transaktio(engine: Engine, *, kirjoitus: bool) -> Generator[Session, None, None]:
    """Omista yksi istunto ja vahvista kaikki sen muutokset yhdessä."""
    # Session.begin tekee commitin vain normaalisti päättyvälle lohkolle.
    # Myös HTTPException johtaa rollbackiin. Ulompi with sulkee istunnon.
    with Session(engine, expire_on_commit=False) as db, db.begin():
        # Varaus tehdään ENNEN ensimmäistä lukua. Toinen kirjoittaja odottaa
        # ja näkee vuorollaan edellisen siirron, mittauksen tai tilanvaihdon.
        db.connection().exec_driver_sql("BEGIN IMMEDIATE" if kirjoitus else "BEGIN")
        yield db


def istunto(request: Request) -> Iterator[Session]:
    """FastAPI antaa yieldin palauttaman SQLModel-istunnon reitin db-parametriksi."""
    # GET tarvitsee vain lukuoikeuden. Muut reitit varaavat kirjoitusvuoron
    # jo ennen kuin ne tarkistavat esimerkiksi anturin nykytilan.
    with transaktio(request.state.engine, kirjoitus=request.method != "GET") as db:
        yield db


# function sulkee riippuvuuden ennen vastauksen lähettämistä. Näin myös
# vahvistuksessa tapahtunut tietokantavirhe voidaan palauttaa asiakkaalle.
Istunto = Annotated[Session, Depends(istunto, scope="function")]


def hae_anturi(db: Session, anturi_id: int) -> Anturi:
    """Hae polun tai suodattimen laite saman transaktion sisällä."""
    anturi = db.get(Anturi, anturi_id)
    if anturi is None:
        raise HTTPException(404, "Anturia ei löytynyt.")
    return anturi
