"""Mittaus- ja virhehakujen yhteinen aikavälirajaus."""

from typing import Annotated

from fastapi import Depends, HTTPException, Query
from pydantic import AwareDatetime

from database import aikaleima


def aikavali(
    alku: Annotated[AwareDatetime | None, Query(description="Alkuhetki, esim. 2026-01-01T00:00:00Z")] = None,
    loppu: Annotated[AwareDatetime | None, Query(description="Loppuhetki, esim. 2026-12-31T23:59:59Z")] = None,
) -> tuple[str, str] | None:
    if alku is None and loppu is None:
        return None
    if alku is not None and loppu is not None and alku > loppu:
        raise HTTPException(422, "Alku ei saa olla lopun jälkeen.")
    try:
        # Puuttuva raja jää kaikkien ISO-aikaleimojen ulkopuolelle.
        return (aikaleima(alku) if alku else "", aikaleima(loppu) if loppu else "9999-12-31T23:59:59.999999+00:00")
    except OverflowError:
        raise HTTPException(422, "Aikaa ei voi muuntaa UTC-ajaksi.")


Aikavali = Annotated[tuple[str, str] | None, Depends(aikavali)]
