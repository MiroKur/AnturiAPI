"""Rajapinnan JSON-mallit ja yhteiset kenttien rajoitukset."""

# Literal rajaa sallitut tilat. Pydanticin Field kertoo samat rajat sekä
# FastAPIn tekemälle tarkistukselle että OpenAPI-kuvaukselle.
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, BeforeValidator, ConfigDict, Field, field_validator

from enums import Lahde, Syy, Tila


def tarkista_tunnus(arvo: object) -> object:
    """Polku ja hakuehdot tulevat tekstinä. Esimerkiksi 1.0 ei ole tunniste."""
    # JSON-lukuihin sovelletaan erikseen Syote-mallin tiukkoja tyyppisääntöjä.
    if isinstance(arvo, str) and not (arvo.isascii() and arvo.isdecimal()):
        raise ValueError("Anna kokonaislukutunnus.")
    return arvo


# Annotated liittää kokonaislukuun tarkistusohjeet. Tunnus on positiivinen ja mahtuu SQLiten
# etumerkilliseen 64-bittiseen kokonaislukuun.
Tunnus = Annotated[
    int,
    Field(gt=0, le=2**63 - 1, description="Positiivinen kokonaislukutunnus."),
    BeforeValidator(tarkista_tunnus),
]
# Sama sääntö tarkistaa sekä polun lohkotunnuksen että JSON-kentän. Ankkurit rajaavat
# tarkistuksen koko merkkijonoon.
Lohko = Annotated[
    str,
    Field(
        pattern=r"^[a-zA-Z0-9_-]{1,32}$",
        examples=["A13_13"],
        description="Lohkon tunnus, 1–32 merkkiä. Kirjainkoko vaikuttaa hakuun.",
    ),
]


# Kaikki saapuvat JSON-rungot perivät nämä asetukset. strict estää esimerkiksi merkkijonon "32"
# tulkinnan kokonaislukutunnukseksi ja forbid hylkää ylimääräiset kentät.
class Syote(BaseModel):
    # Esimerkiksi anturin tilaa ei voi antaa luonnin yhteydessä.
    model_config = ConfigDict(extra="forbid", strict=True)


# Hallinta tietää tunnuksen ja sijainnin. examples näyttää Swaggerissa esimerkin, mutta arvo
# pitää antaa jokaisessa pyynnössä.
class UusiAnturi(Syote):
    id: Tunnus = Field(examples=[32])
    lohko: Lohko


# Erillinen syötemalli estää tunnuksen ja tilan muuttamisen lohkon vaihdon yhteydessä.
class LohkonVaihto(Syote):
    lohko: Lohko


# Pydantic tarkistaa tilan nimen. services.tilat ratkaisee nykytilan
# perusteella, saako anturi siirtyä pyydettyyn tilaan.
class TilanVaihto(Syote):
    # JSON sisältää merkkijonon. Vain tälle kentälle sallitaan muunnos
    # tunnetuksi Enum-jäseneksi, muut Syote-kentät pysyvät tiukkoina.
    tila: Tila = Field(strict=False, examples=["normaali"])


# Laitteen omalla reitillä hyväksytään vain virhe. Tämä rajaa viestin sisällön, mutta ei
# tunnista lähettäjää.
class Virheilmoitus(Syote):
    tila: Literal["virhe"] = Field(examples=["virhe"])


# Laite lähettää vain lämpötilan. Tunnus on URL-polussa ja palvelin lisää aikaleiman. Alaraja on
# ensimmäinen mahdollinen kymmenesosa absoluuttisen nollapisteen yläpuolella.
class UusiMittaus(Syote):
    lampotila: float = Field(
        ge=-273.1,
        multiple_of=0.1,
        allow_inf_nan=False,
        description="Celsius-asteina, yhden desimaalin tarkkuudella.",
        examples=[21.4],
    )

    # Pydantic kutsuu tarkistusta automaattisesti. classmethod saa luokan (cls), koska valmista
    # mittausoliota ei vielä ole. ValueError muuttuu HTTP-virheeksi 422.
    @field_validator("lampotila")
    @classmethod
    def tarkista_tarkkuus(cls, arvo: float) -> float:
        # multiple_of sallii pienen liukulukupoikkeaman. Älä pyöristä syötettä.
        if round(arvo, 1) != arvo:
            raise ValueError("Anna lämpötila yhden desimaalin tarkkuudella.")
        return arvo


# Tästä alkavat vastausmallit. FastAPI tarkistaa palautetut kentät reitin response_model-
# mallilla ja esittää rakenteen Swaggerissa.
class Anturi(BaseModel):
    id: Tunnus
    lohko: Lohko
    tila: Tila


# id yksilöi poistettavan mittauksen. anturi_id kertoo, mille laitteelle se kuuluu.
# AwareDatetime edellyttää aikavyöhyketietoa.
class Mittaus(BaseModel):
    id: Tunnus
    anturi_id: Tunnus
    lampotila: float = Field(description="Lämpötila celsiusasteina.")
    aika: AwareDatetime


# Perintä tuo mukaan id-, lohko- ja tila-kentät. Yksittäisen anturin näkymään lisätään
# mittaukset, jolloin tavallinen anturilista pysyy pienenä.
class AnturinTiedot(Anturi):
    mittaukset: list[Mittaus]


# Uusi anturi näkyy heti. None muuttuu JSON-arvoksi null, jotta puuttuva mittaus erottuu aidosta
# nollasta.
class LohkonAnturi(BaseModel):
    id: Tunnus
    tila: Tila
    viimeisin_mittaus: Mittaus | None


# Yksi rivi kertoo siirtymän molemmat päät. Graafi poimii näistä vain ne, joiden uusi tila on
# virhe.
class Tilamuutos(BaseModel):
    anturi_id: Tunnus
    vanha_tila: Tila
    uusi_tila: Tila
    lahde: Lahde
    syy: Syy
    aika: AwareDatetime


# detail vastaa sekä HTTPException-virheitä että main.py:n omia JSON-vastauksia.
class Virhe(BaseModel):
    detail: str = Field(description="Virheen syy selkokielellä.")


# Vain reitit, joilla haetaan olemassa olevaa anturia, tarvitsevat tämän
# OpenAPI-kuvauksen. Varsinaisen poikkeuksen nostaa database.hae_anturi.
ANTURIA_EI_LOYDY = {404: {"model": Virhe, "description": "Anturia ei löytynyt."}}


# Lohkon luonnissa ensimmäinen laite saa lohkonsa ulommasta viestistä.
# Syote kieltää ylimääräiset kentät myös sisäkkäisessä JSON-oliossa.
class EnsimmainenAnturi(Syote):
    id: Tunnus = Field(examples=[32])


class UusiLohko(Syote):
    tunniste: Lohko
    ensimmainen_anturi: EnsimmainenAnturi


# Sama pelkistetty malli käy POST-vastaukseen sekä listaan ja yksittäishakuun.
# Varsinaiset mittaustiedot pyydetään erikseen lohkon anturireitiltä.
class LohkonTiedot(BaseModel):
    tunniste: Lohko
