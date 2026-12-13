"""Mittaus- ja virhehakujen yhteinen aikavälirajaus."""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, HTTPException, Query
from pydantic import AwareDatetime

from database import aikaleima


# FastAPI lukee alku- ja loppuarvot osoitteen kyselyosasta. Query antaa kentille ohjeet
# Swaggerissa. AwareDatetime vaatii tiedon aikavyöhykkeestä.
def aikavali(
    alku: Annotated[
        AwareDatetime | None, Query(description="Alkuhetki, esim. 2026-01-01T00:00:00Z")
    ] = None,
    loppu: Annotated[
        AwareDatetime | None, Query(description="Loppuhetki, esim. 2026-12-31T23:59:59Z")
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
