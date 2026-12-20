"""Rekisteröinti ja siirto toteuttavat lohkon vähimmäisehdon yhdessä transaktiossa."""

from fastapi import HTTPException
from sqlmodel import Session, select

from database import hae_anturi
from models import Anturi, Lohko, nyt


def hae_tai_luo(db: Session, tunniste: str, *, vain_uusi: bool = False) -> Lohko:
    """Hae julkisella tunnisteella. POST /lohkot vaatii aina uuden tunnisteen."""
    lohko = db.exec(select(Lohko).where(Lohko.tunniste == tunniste)).one_or_none()
    if lohko is not None:
        if vain_uusi:
            raise HTTPException(409, "Lohkotunniste on jo käytössä.")
        return lohko

    lohko = Lohko(tunniste=tunniste)
    db.add(lohko)
    # flush lähettää INSERTin ja antaa lohkolle id:n anturin viiteavainta
    # varten. Commit tulee vasta database.transaktiossa, joten lohko voidaan
    # yhä perua, jos ensimmäisen anturin lisääminen epäonnistuu.
    db.flush()
    return lohko


def rekisteroi(db: Session, anturi_id: int, tunniste: str, *, vain_uusi: bool = False) -> Anturi:
    """Kummankin POST-reitin yhteinen luonti. Lukko on jo varattu ennen tarkistusta."""
    if db.get(Anturi, anturi_id) is not None:
        raise HTTPException(409, "Anturin tunnus on jo käytössä.")
    lohko = hae_tai_luo(db, tunniste, vain_uusi=vain_uusi)
    hetki = nyt()
    anturi = Anturi(id=anturi_id, lohko_id=lohko.id, luotu=hetki, valvonta_alkanut=hetki)
    db.add(anturi)
    return anturi


def siirra(db: Session, anturi_id: int, tunniste: str) -> Anturi:
    """Vaihda vain viiteavain. Mittaukset, historia ja kellot kuuluvat laitteelle."""
    anturi = hae_anturi(db, anturi_id)
    vanha_id = anturi.lohko_id
    kohde = hae_tai_luo(db, tunniste)
    if kohde.id == vanha_id:
        return anturi
    anturi.lohko_id = kohde.id
    # Lähetä UPDATE ennen jäsenhakua. LIMIT 1 riittää kertomaan, onko
    # lähteessä ketään. Toinen kirjoittaja ei voi lisätä jäsentä väliin.
    db.flush()
    jasen = db.exec(select(Anturi.id).where(Anturi.lohko_id == vanha_id).limit(1)).first()
    if jasen is None:
        db.delete(db.get(Lohko, vanha_id))
    return anturi
