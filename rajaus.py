"""Mittaus- ja virhehakujen yhteinen aikavälirajaus."""

# re-moduuli tarkistaa tekstin muodon. Pydantic tarkistaa sen jälkeen esimerkiksi
# kuukauden päivät. datetime ja UTC tarvitaan avoimien välien rajoihin.
import re
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, HTTPException, Query, Request
from pydantic import AwareDatetime, BeforeValidator

from database import aikaleima


def vain_parametrit(*nimet: str):
    """Rajaa yhden reitin kyselyparametrit reitittimen antamiin nimiin."""

    # Ulompi funktio ajetaan reitin rekisteröinnissä. Sisempi muistaa nimet
    # ja FastAPI kutsuu sitä kullekin pyynnölle ennen varsinaista reittiä.
    def tarkista(request: Request):
        # Esimerkiksi ?alk=... palauttaisi muuten vahingossa oletushaun.
        # getlist löytää myös saman avaimen useat arvot, joista FastAPI
        # käyttäisi tavallisesti vain viimeistä.
        for nimi in request.query_params:
            if nimi not in nimet:
                raise HTTPException(422, "Tuntematon kyselyparametri. Tarkista haun kentät.")
            if len(request.query_params.getlist(nimi)) > 1:
                raise HTTPException(422, "Anna kukin kyselyparametri vain kerran.")

    return Depends(tarkista)


def tarkista_aikateksti(arvo: str) -> str:
    """Estä Unix-sekuntien tulkinta päiväykseksi ja mikrosekuntien katkaisu."""
    if not re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
        r"(?:[.][0-9]{1,6})?(?:Z|[+-][0-9]{2}:[0-9]{2})",
        arvo,
    ):
        raise ValueError("Anna ISO 8601 -aika aikavyöhykkeineen.")
    return arvo


# BeforeValidator saa URL:n arvon ennen muunnosta päivämääräolioksi.
Aikaraja = Annotated[AwareDatetime, BeforeValidator(tarkista_aikateksti)]


# FastAPI lukee alku- ja loppuarvot osoitteen kyselyosasta. Query antaa kentille ohjeet
# Swaggerissa. AwareDatetime vaatii tiedon aikavyöhykkeestä.
def aikavali(
    alku: Annotated[
        Aikaraja | None, Query(description="Alkuhetki mukana, esim. 2026-01-01T00:00:00Z")
    ] = None,
    loppu: Annotated[
        Aikaraja | None, Query(description="Loppuhetki mukana, esim. 2026-12-31T23:59:59Z")
    ] = None,
) -> tuple[str, str] | None:
    # None kertoo anturireitille, että oletusraja 10 on voimassa. Virhehaussa sama arvo
    # tarkoittaa koko historiaa.
    if alku is None and loppu is None:
        return None
    # Yhtä suuret rajat sallitaan, jotta yksikin tarkka havaintohetki voidaan hakea.
    if alku is not None and loppu is not None and alku > loppu:
        raise HTTPException(422, "Alku ei saa olla lopun jälkeen.")
    try:
        # Avoimen välin puuttuvaksi rajaksi asetetaan pienin tai suurin mahdollinen aika.
        alaraja = alku or datetime.min.replace(tzinfo=UTC)
        ylaraja = loppu or datetime.max.replace(tzinfo=UTC)
        # Esimerkiksi 12.00 Suomen talviaikaa ja 10.00 UTC tuottavat samat hakurajat.
        return aikaleima(alaraja), aikaleima(ylaraja)
    # Vuoden 1 tai 9999 reunalla aikavyöhykkeen muunnos voi ylittää Pythonin tukeman ajanjakson.
    except OverflowError:
        raise HTTPException(422, "Aikaa ei voi muuntaa UTC-ajaksi.")


# Depends pyytää FastAPIa suorittamaan aikavali-funktion ennen reittiä. Reitin vali-parametri
# saa valmiin rajaparin tai arvon None.
Aikavali = Annotated[tuple[str, str] | None, Depends(aikavali)]
