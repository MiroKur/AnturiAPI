"""Samat merkkijonot JSON-viesteihin, tilasääntöihin ja SQLiten sarakkeisiin."""

from enum import StrEnum


# Pythonissa käytetään nimeä Tila.NORMAALI. StrEnum-jäsenen arvo on
# "normaali", jonka Pydantic kirjoittaa vastaukseen ja models.py kantaan.
class Tila(StrEnum):
    NORMAALI = "normaali"
    VIRHE = "virhe"
    HUOLTO = "huolto"
    POIS_KAYTOSTA = "pois_kaytosta"


# Lähde kertoo, mikä reitti tai tehtävä sai aikaan muutoksen. Vanha kanta
# ei erottanut lähteitä, joten migraatio käyttää arvoa TUNTEMATON.
class Lahde(StrEnum):
    ANTURI = "anturi"
    HALLINTA = "hallinta"
    VALVONTA = "valvonta"
    TUNTEMATON = "tuntematon"


class Syy(StrEnum):
    YLEINEN_VIRHE = "yleinen_virhe"
    TILANVAIHTO = "tilanvaihto"
    YHTEYSKATKO = "yhteyskatko"
    TUNTEMATON = "tuntematon"
