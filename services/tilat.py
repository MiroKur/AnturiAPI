"""Tilakone on yhteinen hallinnalle, laitteen omalle ilmoitukselle ja valvonnalle."""

from datetime import datetime

from fastapi import HTTPException
from sqlmodel import Session

from enums import Lahde, Syy, Tila
from models import Anturi, Tilamuutos

# Avaimena on nykytila. Joukko luettelee sallitut seuraavat tilat.
SIIRTYMAT = {
    Tila.NORMAALI: {Tila.VIRHE, Tila.HUOLTO, Tila.POIS_KAYTOSTA},
    Tila.VIRHE: {Tila.NORMAALI, Tila.HUOLTO},
    Tila.HUOLTO: {Tila.NORMAALI},
    Tila.POIS_KAYTOSTA: {Tila.NORMAALI},
}
# Reitti tai valvonta antaa lähteen. Siitä johdetaan historiarivin syy,
# jotta asiakas ei voi itse valita tapahtumalle toista selitystä.
SYYT = {
    Lahde.ANTURI: Syy.YLEINEN_VIRHE,
    Lahde.HALLINTA: Syy.TILANVAIHTO,
    Lahde.VALVONTA: Syy.YHTEYSKATKO,
}


def aseta_tila(db: Session, anturi: Anturi, uusi: Tila, lahde: Lahde, hetki: datetime) -> None:
    """Muuta kutsujan lukemaa oliota. Kutsuja pitää kirjoituslukon vahvistukseen asti."""
    vanha = anturi.tila
    if vanha == uusi:
        # Uusinta ei saa siirtää hiljaisuuden määräaikaa eteenpäin.
        return
    if uusi not in SIIRTYMAT[vanha] or (lahde != Lahde.HALLINTA and uusi != Tila.VIRHE):
        raise HTTPException(409, f"Siirtymä {vanha} → {uusi} ei ole sallittu.")
    anturi.tila = uusi
    if uusi == Tila.NORMAALI:
        anturi.valvonta_alkanut = hetki
    # Session seuraa anturin muutosta. Historia lisätään samaan istuntoon,
    # joten historiavirhe peruu samalla myös nykytilan ja jakson muutokset.
    db.add(
        Tilamuutos(
            anturi_id=anturi.id,
            vanha_tila=vanha,
            uusi_tila=uusi,
            aika=hetki,
            lahde=lahde,
            syy=SYYT[lahde],
        )
    )
