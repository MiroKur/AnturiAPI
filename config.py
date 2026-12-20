"""Yhteiset aikavälit sekunteina ja käynnistyksessä luettava CORS-asetus."""

import os
from urllib.parse import urlsplit

# Mittausväli on suunnitteluoletus. Se ei rajoita vastaanottotahtia.
MITTAUSVALI = 10
VIKAKYNNYS = 300
TARKISTUSVALI = 10


def sallitut_originit() -> list[str]:
    """Lue pilkuin erotellut selaimen lähtöosoitteet käynnistyksessä."""
    originit = []
    for arvo in os.getenv("ANTURIAPI_CORS_ORIGINS", "").split(","):
        origin = arvo.strip()
        if not origin:
            continue
        # Origin sisältää protokollan, palvelimen ja mahdollisen portin.
        # Virheellinen asetus pysäyttää käynnistyksen. Erityisesti tähti
        # avaisi Starletten CORS-tarkistuksen kaikille lähtöosoitteille.
        osat = urlsplit(origin)
        if (
            osat.scheme not in ("http", "https")
            or not osat.hostname
            or osat.username is not None
            or origin != f"{osat.scheme}://{osat.netloc}"
            or "*" in origin
            or not origin.isascii()
            or any(merkki.isspace() for merkki in origin)
        ):
            raise ValueError("Tarkista ANTURIAPI_CORS_ORIGINS. Anna vain HTTP(S)-origineja.")
        # urlsplit tarkistaa portin numeron ja sallitun välin vasta sitä luettaessa.
        if osat.port == 0 or osat.netloc.endswith(":"):
            raise ValueError("Tarkista CORS-originin portti.")
        originit.append(origin)
    return originit
