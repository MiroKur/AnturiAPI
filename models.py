"""Tietokannan neljä taulua. HTTP-viestien kentät määrittelee schemas.py."""

from datetime import UTC, datetime

from sqlalchemy import CheckConstraint, Enum, Index, String, TypeDecorator
from sqlmodel import Field, SQLModel

from enums import Lahde, Syy, Tila


def nyt() -> datetime:
    """Palauta palvelimen kellonaika. Reitti käyttää samaa hetkeä koko tapahtumalle."""
    return datetime.now(UTC)


class UTCAika(TypeDecorator):
    """Säilytä aikavyöhyke myös SQLite-lukukierroksella."""

    # SQLiten tavallinen datetime-muunnos kadottaisi UTC-poikkeaman.
    # Samassa muodossa olevat tekstit järjestyvät myös indeksissä ajan mukaan.
    impl = String
    cache_ok = True

    def process_bind_param(self, value, dialect):
        # SQLAlchemy kutsuu tätä myös WHERE-ehdon aikarajoille.
        if value is None:
            return None
        if value.utcoffset() is None:
            raise ValueError("Aikaleimasta puuttuu aikavyöhyke.")
        return value.astimezone(UTC).isoformat(timespec="microseconds")

    def process_result_value(self, value, dialect):
        # SQLAlchemy palauttaa palvelulle datetime-olion tekstin sijaan.
        return datetime.fromisoformat(value).astimezone(UTC) if value is not None else None


def valinnat(luokka):
    """Tallenna Enum-jäsenen pieniä kirjaimia käyttävä arvo, älä Python-nimeä."""
    return Enum(
        luokka,
        values_callable=lambda jasenet: [j.value for j in jasenet],
        create_constraint=True,
        validate_strings=True,
    )


# table=True rekisteröi luokan tietokantatauluksi. database.alusta luo
# tyhjään kantaan kaikki näin rekisteröidyt taulut.
class Lohko(SQLModel, table=True):
    __tablename__ = "lohkot"
    # id on sisäinen viiteavainkohde. Käyttäjä tuntee yksilöllisen tunnisteen.
    id: int | None = Field(default=None, primary_key=True)
    tunniste: str = Field(unique=True, max_length=32)


class Anturi(SQLModel, table=True):
    __tablename__ = "anturit"
    __table_args__ = (
        CheckConstraint("id > 0"),
        Index("lohko_idx", "lohko_id"),
        Index("valvonta_idx", "tila", "valvonta_alkanut"),
    )
    id: int = Field(primary_key=True, sa_column_kwargs={"autoincrement": False})
    # Pakollinen vierasavain sitoo anturin lohkoon. RESTRICT sallii
    # lohkon poiston vasta, kun viimeinenkin anturi on siirretty.
    lohko_id: int = Field(foreign_key="lohkot.id", ondelete="RESTRICT")
    tila: Tila = Field(default=Tila.NORMAALI, sa_type=valinnat(Tila))
    # Vanhasta kannasta puuttuu rekisteröintiaika. Sille sallitaan NULL.
    luotu: datetime | None = Field(default=None, sa_type=UTCAika)
    viimeisin_yhteys: datetime | None = Field(default=None, sa_type=UTCAika)
    valvonta_alkanut: datetime = Field(sa_type=UTCAika)


class Mittaus(SQLModel, table=True):
    __tablename__ = "mittaukset"
    __table_args__ = (
        Index("mittaus_idx", "anturi_id", "aika", "id"),
        # Uusittu DELETE vanhalla tunnuksella ei saa poistaa uutta havaintoa.
        {"sqlite_autoincrement": True},
    )
    id: int | None = Field(default=None, primary_key=True)
    anturi_id: int = Field(foreign_key="anturit.id", ondelete="RESTRICT")
    lampotila: float
    aika: datetime = Field(sa_type=UTCAika)


class Tilamuutos(SQLModel, table=True):
    __tablename__ = "tilamuutokset"
    __table_args__ = (
        CheckConstraint("vanha_tila <> uusi_tila"),
        Index("historia_idx", "anturi_id", "aika", "id"),
        Index("virhe_idx", "uusi_tila", "aika", "id"),
    )
    id: int | None = Field(default=None, primary_key=True)
    # RESTRICT estää anturin poiston, jos historiaa tai mittauksia on jäljellä.
    anturi_id: int = Field(foreign_key="anturit.id", ondelete="RESTRICT")
    vanha_tila: Tila = Field(sa_type=valinnat(Tila))
    uusi_tila: Tila = Field(sa_type=valinnat(Tila))
    aika: datetime = Field(sa_type=UTCAika)
    lahde: Lahde = Field(sa_type=valinnat(Lahde))
    syy: Syy = Field(sa_type=valinnat(Syy))
