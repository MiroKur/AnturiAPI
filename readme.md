# AnturiAPI

Tehdashallin anturien rekisteröinti, lämpötilamittaukset ja tilahistoria. Rajapinta käyttää JSONia. Pyyntöjä voi kokeilla suoraan selaimella Swagger UI:ssa.

**[Tekoälyn käyttö ja työn tarkistus](raportti.md#tekoälyn-käyttö-ja-työn-tarkistus)** · [Vaatimusten tarkistus](raportti.md#vaatimusten-tarkistus) · [Swagger UI paikallisella palvelimella](http://127.0.0.1:8000/docs)

## 1. Käynnistys

Tarvitset Python 3.13:n, pipin, venv-moduulin ja kirjoitusoikeuden projektikansioon. Avaa pääte **AnturiAPI**-kansiossa, jossa näkyvät `main.py` ja `requirements.txt`. Jos aloitat GitHubista, tarvitset Gitin ja pääsyn repositorioon. Hae lähdekoodi kummassakin käyttöjärjestelmässä näin.

```sh
git clone https://github.com/MiroKur/AnturiAPI.git
cd AnturiAPI
```

Jos latasit lähdekoodin ZIP-tiedostona, pura se ja siirry kansioon, jossa on `main.py`. SQLite sisältyy Pythoniin. Erillistä tietokantapalvelinta tai ympäristömuuttujia ei tarvita.

### Windows (PowerShell)

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
```

### Linux ja macOS

```bash
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m uvicorn main:app --host 127.0.0.1 --port 8000
```

Jos Debianissa tai Ubuntussa virtuaaliympäristön luonti pysähtyy `ensurepip`-virheeseen, asenna käyttämääsi Python-versiota vastaava venv-paketti (esimerkiksi `python3.13-venv`) ja suorita komennot uudelleen. Jos käytössäsi on jo uv, voit myös korvata ensimmäisen komennon komennolla `uv venv --python 3.13 --seed .venv`.

Avaa **[Swagger UI](http://127.0.0.1:8000/docs)**. Polusta [openapi.json](http://127.0.0.1:8000/openapi.json) saat koneellisesti luettavan kuvauksen. Kirjastojen asennus ja Swaggerin selaintiedostojen lataus verkosta vaativat verkkoyhteyden. API ja tietokanta toimivat paikallisesti.

Ensimmäinen käynnistys luo tyhjän `anturit.sqlite3`-tiedoston ohjelman viereen. Tiedot säilyvät käynnistysten välillä. Pysäytä palvelin painamalla Ctrl+C. Seuraavalla kerralla riittää oman käyttöjärjestelmän viimeinen komento. Jos portti 8000 on varattu, lisää komentoon `--port 8001` ja vaihda portti myös selaimen osoitteeseen.

## 2. Kokeile yhtä anturia

Avaa Swaggerissa haluamasi toiminto, valitse **Try it out**, täytä polun tunnus ja mahdollinen JSON-runko, paina **Execute** ja katso **Server response**. Esimerkki alkaa tyhjästä tietokannasta. Jos tunnus 32 on jo käytössä, käytä toista vapaata tunnusta koko esimerkissä.

| Vaihe | Pyyntö | JSON-runko | Odotettu tulos |
| --- | --- | --- | --- |
| 1 | `POST /anturit` | `{"id":32,"lohko":"A13_13"}` | 201, tila on normaali |
| 2 | `POST /anturit/32/mittaukset` | `{"lampotila":21.4}` | 201, ota vastauksen mittaus-ID talteen |
| 3 | `GET /lohkot/A13_13/anturit` | – | 200, viimeisin arvo on 21,4 °C |
| 4 | `POST /anturit/32/virheet` | `{"tila":"virhe"}` | 200, anturi siirtyy virhetilaan |
| 5 | `POST /anturit/32/mittaukset` | `{"lampotila":22.0}` | 409, mittausta ei tallenneta |
| 6 | `GET /anturit?tila=virhe` | – | 200, listalla on anturi 32 |
| 7 | `PUT /anturit/32/tila` | `{"tila":"normaali"}` | 200, mittauksia voi taas lisätä |
| 8 | `GET /anturit/32/tilamuutokset` | – | 200, kaksi tilamuutosta |
| 9 | `GET /virheet?anturi_id=32` | – | 200, yksi virheen alkamishetki |
| 10 | `PUT /anturit/32/lohko` | `{"lohko":"B1_2"}` | 200, anturi siirtyy uuteen lohkoon |
| 11 | `GET /anturit/32` | – | 200, uusi lohko ja vaiheen 2 mittaus |
| 12 | `DELETE /mittaukset/{mittaus_id}` | – | Käytä vaiheen 2 mittaus-ID:tä. Saat poistetun mittauksen (200). |

### Esimerkkiviestit

Lähetä pyyntöjen rungot otsikolla `Content-Type: application/json`. Älä lisää muita kenttiä. Esimerkkien aika ja mittaustunnus vaihtuvat omassa ajossa.

**Rekisteröinti** · `POST /anturit`

```json
{"id": 32, "lohko": "A13_13"}
```

Palvelin vastaa koodilla 201 ja lisää oletustilan.

```json
{"id": 32, "lohko": "A13_13", "tila": "normaali"}
```

**Mittaus** · `POST /anturit/32/mittaukset`

```json
{"lampotila": 21.4}
```

Vastauksessa (201) `id` yksilöi mittauksen. Poistopolku olisi tässä tapauksessa `/mittaukset/7`.

```json
{"id": 7, "anturi_id": 32, "lampotila": 21.4, "aika": "2026-12-13T10:00:00Z"}
```

**Virheen alku** · `POST /anturit/32/virheet` saa rungon `{"tila":"virhe"}`. Sen jälkeen `GET /virheet?anturi_id=32` palauttaa esimerkiksi seuraavan listan (200).

```json
[
  {"anturi_id": 32, "vanha_tila": "normaali", "uusi_tila": "virhe", "aika": "2026-12-13T10:05:00Z"}
]
```

Jos lähetät nyt uuden mittauksen, saat koodin 409 ja seuraavan viestin.

```json
{"detail": "Virhetilassa oleva anturi ei voi lähettää mittauksia."}
```

### Syötteet ja aikahaku

- Anturin tunnus on yksilöllinen positiivinen kokonaisluku. Lohkotunnus on 1–32 merkkiä pitkä. Sallitut merkit ovat A–Z, a–z, 0–9, alaviiva ja yhdysmerkki. Isot ja pienet kirjaimet erotellaan.
- Anna lämpötila JSON-lukuna celsiusasteina. Käytä desimaalipistettä. Esimerkiksi `21.4` ja `21.0` kelpaavat, `21.45` ja merkkijono `"21.4"` hylätään. Myös kokonaisluku `21` tarkoittaa 21,0 astetta.
- `GET /anturit/32` palauttaa enintään kymmenen uusinta mittausta, uusin ensin. `alku` tai `loppu` poistaa lukumäärärajan. Molemmat rajat otetaan mukaan. Myös `GET /virheet` hyväksyy samat aikarajat.
- Käytä ISO 8601 -muotoa, esimerkiksi `2026-03-01T10:00:00Z`. Sekunnin perään voi lisätä pisteen ja 1–6 numeroa. Myös poikkeama UTC-ajasta, kuten `+02:00`, kelpaa Z:n sijaan. Anna kukin kyselyparametri vain kerran. Esimerkiksi `Z` tarkoittaa UTC-aikaa. Jos käytät plusmerkkiä suoraan URL-osoitteessa, koodaa se muodossa `%2B`. Swaggerissa voit kirjoittaa kenttään suoraan `+02:00`.
- Kokeile tarkkaa aikahakua kopioimalla yhden tallennetun mittauksen `aika` sekä alku- että loppukenttään ennen mittauksen poistamista.

```http
GET /anturit/32?alku=2026-12-13T00:00:00Z&loppu=2026-12-13T23:59:59.999999Z
```

### Kaikki REST-operaatiot

Aaltosulkeissa oleva nimi korvataan oikealla arvolla. Valinnaiset hakuehdot annetaan URL:n kyselyosassa. Lista voi olla tyhjä.

| Metodi ja polku | Runko tai hakuehdot | Onnistunut vastaus |
| --- | --- | --- |
| `POST /anturit` | `id`, `lohko` | 201 · Anturi |
| `GET /anturit` | valinnainen `tila` | 200 · lista antureista |
| `GET /anturit/{anturi_id}` | valinnaiset `alku`, `loppu` | 200 · AnturinTiedot mittauksineen |
| `PUT /anturit/{anturi_id}/lohko` | `lohko` | 200 · Anturi uudessa lohkossa |
| `GET /lohkot/{lohko}/anturit` | – | 200 · lista, jossa viimeisin mittaus tai `null` |
| `POST /anturit/{anturi_id}/mittaukset` | `lampotila` | 201 · Mittaus |
| `DELETE /mittaukset/{mittaus_id}` | – | 200 · poistettu Mittaus |
| `POST /anturit/{anturi_id}/virheet` | `tila` on aina `virhe` | 200 · Anturi |
| `PUT /anturit/{anturi_id}/tila` | `tila` on `normaali` tai `virhe` | 200 · Anturi |
| `GET /anturit/{anturi_id}/tilamuutokset` | – | 200 · kaikki siirtymät aikajärjestyksessä |
| `GET /virheet` | valinnaiset `anturi_id`, `alku`, `loppu` | 200 · vikojen alkamishetket vanhimmasta alkaen |

### Virhetilanteet

Varsinainen API kertoo syyn JSON-kentässä `detail`.

| Koodi tai oire | Miten edetä |
| --- | --- |
| 404 | Tarkista anturin tai mittauksen tunnus. Jo poistettua mittausta ei löydy. |
| 409 | Käytä vapaata anturitunnusta. Jos laite on virhetilassa, tarkista se ennen palautusta hallintareitillä. |
| 422 | Tarkista kentät, tietotyypit, desimaalit, sallitut tilat ja aikarajojen järjestys. |
| 500 | Tarkista palvelimen loki. Asiakkaalle ei näytetä teknistä virhettä. |
| 503 | Tarkista tietokantatiedoston saatavuus ja lukitus. Yritä myöhemmin uudelleen. |
| Palvelin ei käynnisty | Tarkista työhakemisto, Python-versio, kirjoitusoikeus ja vapaa portti. Alustusvirhe näkyy päätteessä ennen HTTP-palvelun alkamista. |
| Swagger näyttää tyhjää | Kokeile ensin `/openapi.json`. Tarkista, että selain voi ladata Swaggerin tiedostot osoitteesta `cdn.jsdelivr.net`. |

## 3. Automaattiset testit

Suorita asennuksen jälkeen projektikansiossa. Palvelimen ei tarvitse olla käynnissä. Testit luovat omat väliaikaiset tietokantansa.

**Windows**

```powershell
.\.venv\Scripts\python.exe -m unittest -v
```

**Linux ja macOS**

```bash
.venv/bin/python -m unittest -v
```

Suunnittelu, rajaukset, testien tulkinta sekä tekoälyn käyttö kuvataan tiedostossa [raportti.md](raportti.md). Kehitysvaiheet näkyvät komennolla `git log --oneline`, jos Git on asennettu.

Testien pitäisi päättyä tulokseen `OK` (27 testiä). Testit käyttävät FastAPIn TestClientiä ja Pythonin unittest-kirjastoa. Ne eivät tarvitse Swaggerin verkkotiedostoja.

## 4. CORS ja paikallinen käyttö

Käytä palvelua luotetulla koneella. Kutsujia ei tunnisteta. Swagger ja API toimivat samasta osoitteesta. Vieraille origineille ei oletuksena anneta selaimen lukulupaa. CORS ei estä esimerkiksi suoraa HTTP-pyyntöä.

Jos tarvitset erillistä selainasiakasta, aseta ennen käynnistystä vain tarvitsemasi originit. Erota useat arvot pilkulla. Anna protokolla, palvelin ja tarvittaessa portti ilman polkua tai loppukauttaviivaa.

**PowerShell**

```powershell
$env:ANTURIAPI_CORS_ORIGINS = "http://localhost:3000"
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
```

**Linux**

```bash
ANTURIAPI_CORS_ORIGINS=http://localhost:3000 .venv/bin/python -m uvicorn main:app --host 127.0.0.1 --port 8000
```

Vain GET, POST, PUT ja DELETE ovat sallittuja. JSONia varten sallitaan Content-Type. Tunnistetietoja ei sallita CORS-asetuksissa. Selain tekee tarvittaessa OPTIONS-esikyselyn automaattisesti. PowerShellissä poista asetus komennolla `Remove-Item Env:ANTURIAPI_CORS_ORIGINS` ja käynnistä palvelin uudelleen. Linux-esimerkin asetus koskee vain yhtä käynnistystä.

## 5. Projektin rakenne

```text
AnturiAPI/
├── main.py              FastAPI, käynnistys, CORS ja virheet
├── database.py          SQLite, taulut, yhteydet ja transaktiot
├── models.py            Pydanticin syöte- ja vastausmallit
├── rajaus.py            hakuehdot ja UTC-aikavälit
├── routers/
│   ├── __init__.py      Python-paketin alustus
│   ├── anturit.py       anturit ja lohkot
│   ├── mittaukset.py    mittauksen lisäys ja poisto
│   └── tilat.py         tila, historia ja virheet
├── test_api.py          rajapinnan ja tietokannan testit
├── test_cors.py         selaimen CORS-käytännön testit
├── requirements.txt     asennettavat versiot
├── .gitignore           paikallisten tiedostojen rajaus
├── readme.md            käyttöohje
└── raportti.md          suunnitteluratkaisut ja tarkistukset
```

## Miten tiedostot liittyvät toisiinsa?

Seuraa esimerkin mittausta 21,4 °C. Anturi 32 on jo rekisteröity. Pyyntö on `POST /anturit/32/mittaukset` ja runko `{"lampotila":21.4}`.

| Vaihe | Koodin kohta | Miksi tätä tarvitaan? |
| --- | --- | --- |
| 1. Käynnistys | [main.py](main.py) · `lifespan` ja `include_router` | Uvicorn lataa sovelluksen. Reitittimet yhdistävät polut funktioihin, ja alustus luo puuttuvat taulut ennen ensimmäistä pyyntöä. |
| 2. Syötteen tarkistus | [models.py](models.py) · `Tunnus`, `UusiMittaus` | FastAPI saa vaaditut tyypit reittifunktion parametreista. Pydantic tarkastaa arvot. Jos lämpötila on 21,45, käsittely päättyy jo tässä koodiin 422. |
| 3. Tilatarkistus | [routers/mittaukset.py](routers/mittaukset.py) · `lisaa_mittaus` | Reitti kutsuu funktiota `hae_anturi`. Olematon laite saa 404:n. Virhetilassa oleva laite saa 409:n. |
| 4. Tallennus | [database.py](database.py) · `yhteys`, `aikaleima` | Reitti suorittaa INSERT-lauseen samassa transaktiossa kuin tilatarkistuksen. SQLiten antama `lastrowid` yksilöi uuden mittauksen. |
| 5. Vastaus | [routers/mittaukset.py](routers/mittaukset.py) · `return Mittaus(...)` | Paluu sulkee with-lohkon ja vahvistaa muutoksen. FastAPI lähettää mittaustunnuksen, anturitunnuksen, arvon ja ajan JSONina koodilla 201. |
| 6. Lukeminen | [routers/anturit.py](routers/anturit.py) · `anturin_tiedot` ja [rajaus.py](rajaus.py) · `aikavali` | GET-pyyntö lukee arvon tietokannasta. Ilman aikarajoja se näyttää enintään kymmenen uusinta mittausta. |

**Kokeile seuraavaksi vikaa.** Avaa [routers/tilat.py](routers/tilat.py) ja seuraa funktioita `ilmoita_virhe` ja `aseta_tila`. Mikä rivi estää toisen historiakirjauksen, jos sama ilmoitus lähetetään uudelleen? Etsi vertailu `anturi["tila"] == uusi_tila` ja sen jälkeinen paluu. Tarkista sama sääntö [test_api.py](test_api.py)-tiedoston testistä `test_samanaikaiset_ilmoitukset`.
