"""Rajapinnan JSON-mallit ja yhteiset kenttien rajoitukset."""

from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator

Tunnus = Annotated[int, Field(gt=0, le=2**63 - 1)]
Lohko = Annotated[str, Field(pattern=r"^[a-zA-Z0-9_-]{1,32}$", examples=["A13_13"])]
Tila = Literal["normaali", "virhe"]


class Syote(BaseModel):
    # Esimerkiksi anturin tilaa ei voi antaa luonnin yhteydessä.
    model_config = ConfigDict(extra="forbid", strict=True)


class UusiAnturi(Syote):
    id: Tunnus = Field(examples=[32])
    lohko: Lohko


class LohkonVaihto(Syote):
    lohko: Lohko


class TilanVaihto(Syote):
    tila: Tila


class Virheilmoitus(Syote):
    tila: Literal["virhe"]


class UusiMittaus(Syote):
    lampotila: float = Field(
        ge=-273.1,
        multiple_of=0.1,
        allow_inf_nan=False,
        description="Celsius-asteina, yhden desimaalin tarkkuudella.",
        examples=[21.4],
    )

    @field_validator("lampotila")
    @classmethod
    def tarkista_tarkkuus(cls, arvo: float) -> float:
        # multiple_of sallii pienen liukulukupoikkeaman. Älä pyöristä syötettä.
        if round(arvo, 1) != arvo:
            raise ValueError("Anna lämpötila yhden desimaalin tarkkuudella.")
        return arvo


class Anturi(BaseModel):
    id: Tunnus
    lohko: Lohko
    tila: Tila


class Mittaus(BaseModel):
    id: Tunnus
    anturi_id: Tunnus
    lampotila: float = Field(description="Lämpötila celsiusasteina.")
    aika: AwareDatetime


class AnturinTiedot(Anturi):
    mittaukset: list[Mittaus]


class LohkonAnturi(BaseModel):
    id: Tunnus
    tila: Tila
    viimeisin_mittaus: Mittaus | None


class Tilamuutos(BaseModel):
    anturi_id: Tunnus
    vanha_tila: Tila
    uusi_tila: Tila
    aika: AwareDatetime


class Virhe(BaseModel):
    detail: str
