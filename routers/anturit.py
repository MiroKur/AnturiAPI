"""Anturien rekisteröinti, mittaushaku ja lohkonäkymä."""

# APIRouter kokoaa reitit main.py:n include_router-kutsua varten.
# database.py tarjoaa yhteyden ja models.py määrittää viestien kentät.
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from database import hae_anturi, yhteys
from models import (
    ANTURIA_EI_LOYDY,
    Anturi,
    AnturinTiedot,
    Lohko,
    LohkonAnturi,
    LohkonVaihto,
    Tila,
    Tunnus,
    UusiAnturi,
    Virhe,
)
from rajaus import Aikavali, vain_parametrit

# main.py liittää tämän reitittimen sovellukseen. tags ryhmittelee toiminnot Swaggerissa.
router = APIRouter(tags=["Anturit ja lohkot"])


# FastAPI rakentaa JSONista UusiAnturi-olion. Vastauksessa käytetään laajempaa Anturi-mallia,
# koska tietokanta lisää myös tilan.
@router.post(
    "/anturit",
    dependencies=[vain_parametrit()],
    status_code=201,
    response_model=Anturi,
    responses={409: {"model": Virhe, "description": "Tunnus on jo käytössä."}},
    summary="Lisää normaalitilassa oleva anturi",
)
def lisaa_anturi(anturi: UusiAnturi):
    """Anna laitteen oma tunnus ja lohko. Sama tunnus voi kuulua vain yhdelle laitteelle."""
    with yhteys(kirjoitus=True) as db:
        # ON CONFLICT jättää olemassa olevan rivin rauhaan. Yksi SQL-lause hoitaa lisäyksen ja
        # päällekkäisen tunnuksen tarkistuksen.
        tulos = db.execute(
            "INSERT INTO anturit (id, lohko) VALUES (?, ?) ON CONFLICT(id) DO NOTHING",
            (anturi.id, anturi.lohko),
        )
        # Nolla muuttunutta riviä tarkoittaa varattua tunnusta. HTTPException keskeyttää
        # funktion, jolloin onnistumisvastausta 201 ei lähetetä.
        if tulos.rowcount == 0:
            raise HTTPException(409, "Anturin tunnus on jo käytössä.")
        # Luetaan myös tietokannan asettama oletustila samalla yhteydellä ennen vahvistusta.
        return hae_anturi(db, anturi.id)


@router.get(
    "/anturit",
    response_model=list[Anturi],
    dependencies=[vain_parametrit("tila")],
    summary="Listaa anturit tai suodata nykytilan mukaan",
)
# tila puuttuu polusta, joten FastAPI lukee sen kyselyparametrista, esimerkiksi
# /anturit?tila=virhe. Suodatus tehdään suoraan tietokannassa.
def listaa_anturit(
    tila: Annotated[Tila | None, Query(description="Rajaa nykytilan perusteella.")] = None,
):
    """Palauttaa anturit tunnusjärjestyksessä ilman mittauksia. Tyhjä tulos on []."""
    with yhteys() as db:
        if tila is None:
            rivit = db.execute("SELECT * FROM anturit ORDER BY id")
        else:
            rivit = db.execute("SELECT * FROM anturit WHERE tila = ? ORDER BY id", (tila,))
        # Muunnetaan rivit sanakirjoiksi yhteyden ollessa auki. Jos rivejä ei ole, vastaukseksi
        # tulee tyhjä lista.
        return [dict(rivi) for rivi in rivit]


@router.get(
    "/anturit/{anturi_id}",
    response_model=AnturinTiedot,
    responses=ANTURIA_EI_LOYDY,
    dependencies=[vain_parametrit("alku", "loppu")],
    summary="Hae anturi mittauksineen",
)
# Tunnus saadaan polusta. Aikavali tulee rajaus.py:n riippuvuudesta, joka tarkistaa kyselyn
# rajat ennen tätä funktiota.
def anturin_tiedot(anturi_id: Tunnus, vali: Aikavali):
    """Ilman aikarajoja palautetaan 10 uusinta mittausta. Yksikin raja poistaa
    lukumäärärajan. Molemmat päätepisteet ovat mukana. Uusin mittaus tulee ensin."""
    with yhteys() as db:
        # Samalla tarkistetaan, onko anturia olemassa. Tuntematon anturi saa 404:n, mutta
        # tunnettu voi palauttaa tyhjän mittauslistan.
        anturi = hae_anturi(db, anturi_id)
        # DESC tuo uusimman ensin. Jos aikaleimat ovat samat, ratkaisee suurempi mittaustunnus.
        # LIMIT rajoittaa jo tietokannasta luettavat rivit.
        if vali is None:
            rivit = db.execute(
                """
                SELECT * FROM mittaukset WHERE anturi_id = ?
                ORDER BY aika DESC, id DESC LIMIT 10
            """,
                (anturi_id,),
            )
        else:
            rivit = db.execute(
                """
                SELECT * FROM mittaukset WHERE anturi_id = ? AND aika BETWEEN ? AND ?
                ORDER BY aika DESC, id DESC
            """,
                # Tähti purkaa rajaparin. SQL:n kolmeen paikkamerkkiin tulevat tunnus, alku ja
                # loppu. BETWEEN ottaa mukaan myös rajalla olevan mittauksen.
                (anturi_id, *vali),
            )
        # Yhdistetään kahden taulun tulokset yhteen AnturinTiedot-vastaukseen.
        anturi["mittaukset"] = [dict(rivi) for rivi in rivit]
        return anturi


@router.put(
    "/anturit/{anturi_id}/lohko",
    response_model=Anturi,
    responses=ANTURIA_EI_LOYDY,
    dependencies=[vain_parametrit()],
    summary="Siirrä anturi toiseen lohkoon",
)
# Vain sijaintikenttä muuttuu. Mittaukset pysyvät samalla anturilla viiteavaimen ansiosta. Lopun
# haku antaa 404:n, jos tunnusta ei löydy.
def vaihda_lohko(anturi_id: Tunnus, tiedot: LohkonVaihto):
    """Korvaa nykyisen lohkon. Aiemmat mittaukset säilyvät anturilla."""
    with yhteys(kirjoitus=True) as db:
        db.execute("UPDATE anturit SET lohko = ? WHERE id = ?", (tiedot.lohko, anturi_id))
        return hae_anturi(db, anturi_id)


@router.get(
    "/lohkot/{lohko}/anturit",
    response_model=list[LohkonAnturi],
    dependencies=[vain_parametrit()],
    summary="Hae lohkon anturit ja niiden uusimmat mittaukset",
)
# a on anturit-taulun ja m mittaukset-taulun lyhenne. Alikysely valitsee juuri käsiteltävän
# anturin uusimman mittaus-ID:n jokaiselle laitteelle erikseen.
def lohkon_anturit(lohko: Lohko):
    """Jos anturilla ei ole mittauksia, viimeisin_mittaus on null. Tyhjä lohko palauttaa []."""
    with yhteys() as db:
        # LEFT JOIN säilyttää myös ne anturit, joille ei löydy mittausriviä.
        rivit = db.execute(
            """
            SELECT a.id, a.tila, m.id AS mittaus_id, m.lampotila, m.aika
            FROM anturit AS a
            LEFT JOIN mittaukset AS m ON m.id = (
                SELECT id FROM mittaukset WHERE anturi_id = a.id
                ORDER BY aika DESC, id DESC LIMIT 1
            )
            WHERE a.lohko = ? ORDER BY a.id
        """,
            (lohko,),
        )
        # SQL-rivi on litteä. Malli odottaa mittausta omana sisäkkäisenä olionaan, joten
        # rakennamme vastauksen tässä.
        tulos = []
        for rivi in rivit:
            mittaus = None
            # Tarkistus kohdistuu tunnukseen. Lämpötilan totuusarvon tarkistus hävittäisi
            # kelvollisen 0,0 asteen mittauksen.
            if rivi["mittaus_id"] is not None:
                mittaus = {
                    "id": rivi["mittaus_id"],
                    "anturi_id": rivi["id"],
                    "lampotila": rivi["lampotila"],
                    "aika": rivi["aika"],
                }
            tulos.append({"id": rivi["id"], "tila": rivi["tila"], "viimeisin_mittaus": mittaus})
        return tulos
