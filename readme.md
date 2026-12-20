# AnturiAPI

Tehdashallin anturien rekisteröinti, lämpötilamittaukset ja tilahistoria. Rajapinta käyttää JSONia. Pyyntöjä voi kokeilla suoraan selaimella Swagger UI:ssa.

[Loppuraportti](raportti.md) kokoaa suunnitteluratkaisut, testitulokset ja oman työpanokseni. [Tekninen kuvaus](docs/suunnittelumuistiinpanot.md) esittelee tietomallin, tilakoneen ja valvonnan. [Tietoturvaohje](SECURITY.md) kuvaa paikallisen käytön rajat.

**Tekoälyn käyttö.** Käytin OpenAI Codexia koodin, testien ja teknisten ohjeiden tuottamiseen sekä ChatGPT:tä suunnittelun ja raportoinnin tukena. Kuvaan työvaiheet ja tekemäni tarkistukset [raportin tekoälyosiossa](raportti.md#tekoälyn-käyttö-ja-oma-työpanokseni).

[Asennus](#1-asennus) · [Vanhan kannan siirto](#vanhan-kannan-siirto) · [Esimerkkiketju](#2-kokeile-yhtä-anturia) · [Reitit](#kaikki-rest-operaatiot) · [Testit](#3-automaattiset-testit)

## 1. Asennus

Tarvitset Python 3.13:n, pipin, venv-moduulin ja kirjoitusoikeuden kansioon. SQLite sisältyy Pythoniin. Erillistä tietokantapalvelinta ei tarvita. GitHubista haettaessa tarvitset Gitin ja pääsyn repositorioon. Kloonaa projekti uuteen kansioon.

```sh
git clone --branch main --single-branch https://github.com/MiroKur/AnturiAPI.git
cd AnturiAPI
```

Jos latasit projektin ZIP-tiedostona, pura se ja siirry kansioon, jossa on `main.py`. Käytä alla oman järjestelmäsi komentoja. Virtuaaliympäristöä ei tarvitse aktivoida.

### Windows (PowerShell)

```powershell
py -3.13 --version
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe --version
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Jos `py` puuttuu, tarkista `python --version`. Jos tulos on 3.13.x, luo ympäristö komennolla `python -m venv .venv`. Varmista ennen asennusta, että myös virtuaaliympäristön versio on 3.13.x.

### Linux

```bash
python3.13 --version
python3.13 -m venv .venv
.venv/bin/python --version
.venv/bin/python -m pip install -r requirements.txt
```

Jos venv ilmoittaa puuttuvasta ensurepip-moduulista, asenna jakelun vastaava venv-paketti (esimerkiksi `python3.13-venv`). Jos koneessa on jo uv, myös `uv venv --python 3.13 --seed .venv` käy ympäristön luontiin.

### Vanhan kannan siirto

**Uudessa asennuksessa siirry suoraan käynnistykseen.** Jos projektissa on jo nykyinen neljän taulun kanta, sitä voi käyttää sellaisenaan. Käynnistys ei muuta vanhaa rakennetta automaattisesti. Vanhan tai tuntemattoman rakenteen kohdalla käynnistys keskeytyy.

Version `31fccc3` kolmen taulun kannan siirto tehdään erikseen. Pysäytä kaikki kantaa käyttävät prosessit ja pidä ne suljettuina vaihdon loppuun asti. Säilytä myös oma varmuuskopio. Alkutilanteessa vanha kanta on projektin juuressa nimellä `anturit.sqlite3`.

1. Aja Windowsissa `.\.venv\Scripts\python.exe migraatio.py` tai Linuxissa `.venv/bin/python migraatio.py`.
2. Ohjelma avaa alkuperäisen vain lukuun. Onnistuneen ajon tulostamassa `siirto-…`-kansiossa on `varmistus.sqlite3` ja tarkistettu `uusi.sqlite3`. Jos saat virheen, älä vaihda kantaa. Mahdollinen `kesken.sqlite3` ei ole valmis kanta.
3. Tarkista kopio esimerkiksi käynnistämällä sovellus erillisessä testikansiossa, johon kopioit uuden tiedoston nimellä `anturit.sqlite3`. Vertaa antureita, mittauksia ja historiaa alkuperäiseen. Käytä tarkistukseen erillistä kopiota, koska valvonta käynnistyy heti.
4. Siirrä pysäytetyn palvelun vanha tiedosto ja mahdolliset samannimiset `-wal`, `-shm` ja `-journal`-sivutiedostot talteen omaan kansioonsa projektin ulkopuolelle. Kopioi valmis `uusi.sqlite3` tyhjälle paikalle nimellä `anturit.sqlite3`. Säilytä varmistus. Palautuksessa pysäytä palvelu, ota nykyinen kanta talteen ja käytä alkuperäistä kantaa vanhan sovellusversion kanssa. Siirron jälkeiset uudet rivit eivät ole vanhassa kopiossa.

Siirto muodostaa lohkot yksilöllisistä tunnisteista. Aiemman historian lähde ja syy ovat `tuntematon`. Tuntematon luontiaika jää tyhjäksi. Viimeiseksi yhteydeksi tulee uusin säilynyt mittausaika, jos sellainen on. Vanhoilla normaalitilan laitteilla ensimmäinen 300 sekunnin jakso alkaa **siirtohetkestä**. Käynnistys ei nollaa jaksoa.

### Käynnistys

Aja **yhdellä työntekijäprosessilla**, jotta samalle tiedostolle käynnistyy vain yksi valvontatehtävä. Osoite rajaa palvelun omalle koneelle.

**Windows**

```powershell
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000 --workers 1
```

**Linux**

```bash
.venv/bin/python -m uvicorn main:app --host 127.0.0.1 --port 8000 --workers 1
```

Avaa [Swagger UI](http://127.0.0.1:8000/docs) tai [OpenAPI-kuvaus](http://127.0.0.1:8000/openapi.json). Swagger lataa selaintiedostoja verkosta. Ensimmäinen käynnistys luo puuttuvan `anturit.sqlite3`-tiedoston ohjelman viereen. Pysäytä palvelin painamalla Ctrl+C. Seuraavalla kerralla riittää käynnistyskomento.

## 2. Kokeile yhtä anturia

> **Palvelin ei generoi mittauksia automaattisesti.** Lähetä jokainen testimittaus itse Swaggerissa pyynnöllä `POST /anturit/32/mittaukset`. Pelkkä anturin rekisteröinti käynnistää jo hiljaisuuden seurannan.

### Mittaus, valvonta ja virheestä palautuminen

Alla olevat ajat ovat projektin omia suunnitteluratkaisuja. Ne on määritelty tiedostossa [config.py](config.py).

| Aika | Merkitys |
| --- | --- |
| 10 s | Fyysisen anturin oletettu mittaus- ja lähetysväli. Voit lähettää testimittauksia omaan tahtiin. |
| Noin 10 s | Palvelin tarkistaa normaalitilassa olevat anturit heti käynnistyessään ja odottaa tarkistusten välissä 10 sekuntia. |
| 300 s | Kun hiljaisuutta on kestänyt vähintään viisi minuuttia, seuraava tarkistus kirjaa yhteyskatkon ja vaihtaa tilaksi `virhe`. Havainto voi viivästyä esimerkiksi palvelimen ollessa pysäytettynä. |

Hiljaisuus lasketaan viimeisestä hyväksytystä mittauksesta tai nykyisen normaalijakson alusta sen mukaan, kumpi on myöhempi. Uudella anturilla jakso alkaa rekisteröinnistä. Palvelimen uudelleenkäynnistys ei nollaa aikaa.

**Palautus virhetilasta** onnistuu tarkastuksen jälkeen pyynnöllä `PUT /anturit/32/tila` ja rungolla `{"tila":"normaali"}`. Palautus aloittaa uuden valvontajakson. Pelkkä mittaus saa virhetilassa vastauksen 409. Pitkä tauko voi siksi lisätä esimerkin historiaan ylimääräisiä tapahtumia.

### Testaa Swaggerissa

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
| 13 | `GET /lohkot/A13_13` | – | 404, viimeinen anturi siirrettiin vaiheessa 10 |
| 14 | `GET /lohkot/A13_13/anturit` | – | 200 ja tyhjä lista |
| 15 | `POST /lohkot` | `{"tunniste":"A13_13","ensimmainen_anturi":{"id":33}}` | 201, lohko ja uusi laite syntyvät yhdessä |
| 16 | `GET /lohkot` | – | 200, tunnisteet A13_13 ja B1_2 |
| 17 | `GET /lohkot/A13_13/anturit` | – | 200, anturin 33 viimeisin mittaus on `null` |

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
  {"anturi_id": 32, "vanha_tila": "normaali", "uusi_tila": "virhe", "aika": "2026-12-13T10:01:00Z", "lahde": "anturi", "syy": "yleinen_virhe"}
]
```

Jos lähetät nyt uuden mittauksen, saat koodin 409 ja seuraavan viestin.

```json
{"detail": "Vain normaalitilassa oleva anturi voi lähettää mittauksia."}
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

### Sallitut tilat

Uusi anturi aloittaa normaalina. Muita tiloja ovat `virhe`, `huolto` ja `pois_kaytosta`. Mittaus hyväksytään vain normaalitilassa. Hallinnan sallitut siirtymät löytyvät [tilakaaviosta](docs/suunnittelumuistiinpanot.md#tilakone). Saman tilan toisto ei lisää historiaa.

### Kaikki REST-operaatiot

Aaltosulkeissa oleva nimi korvataan oikealla arvolla. Valinnaiset hakuehdot annetaan URL:n kyselyosassa. Lista voi olla tyhjä.

| Metodi ja polku | Runko tai hakuehdot | Onnistunut vastaus |
| --- | --- | --- |
| `POST /anturit` | `id`, `lohko` | 201 · Anturi |
| `GET /anturit` | valinnainen `tila` | 200 · lista antureista |
| `GET /anturit/{anturi_id}` | valinnaiset `alku`, `loppu` | 200 · AnturinTiedot mittauksineen |
| `PUT /anturit/{anturi_id}/lohko` | `lohko` | 200 · Anturi uudessa lohkossa |
| `POST /lohkot` | `tunniste`, `ensimmainen_anturi` | 201 · lohkon tunniste |
| `GET /lohkot` | – | 200 · lista lohkoista |
| `GET /lohkot/{tunniste}` | – | 200 · lohkon tunniste |
| `GET /lohkot/{tunniste}/anturit` | – | 200 · lista, jossa viimeisin mittaus tai `null` |
| `POST /anturit/{anturi_id}/mittaukset` | `lampotila` | 201 · Mittaus |
| `DELETE /mittaukset/{mittaus_id}` | – | 200 · poistettu Mittaus |
| `POST /anturit/{anturi_id}/virheet` | `tila` on aina `virhe` | 200 · Anturi |
| `PUT /anturit/{anturi_id}/tila` | `tila` tilakaavion mukaan | 200 · Anturi |
| `GET /anturit/{anturi_id}/tilamuutokset` | – | 200 · kaikki siirtymät aikajärjestyksessä |
| `GET /virheet` | valinnaiset `anturi_id`, `alku`, `loppu` | 200 · vikojen alkamishetket vanhimmasta alkaen |

### Virhetilanteet

Varsinainen API kertoo syyn JSON-kentässä `detail`.

| Koodi tai oire | Miten edetä |
| --- | --- |
| 404 | Tarkista anturin, lohkon tai mittauksen tunnus. Jo poistettua mittausta ei löydy. |
| 409 | Tarkista varattu tunnus tai kielletty tilasiirtymä. Mittaus vaatii normaalitilan. |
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

**Linux**

```bash
.venv/bin/python -m unittest -v
```

Testit käyttävät FastAPIn TestClientiä ja Pythonin unittest-kirjastoa. Ne eivät tarvitse Swaggerin verkkotiedostoja. Onnistunut ajo päättyy merkintään `OK`.

## 4. CORS ja paikallinen käyttö

Käytä palvelua luotetulla koneella. Kutsujia ei tunnisteta. Swagger ja API toimivat samasta osoitteesta. Vieraille origineille ei oletuksena anneta selaimen lukulupaa. CORS ei estä esimerkiksi suoraa HTTP-pyyntöä.

Jos tarvitset erillistä selainasiakasta, aseta ennen käynnistystä vain tarvitsemasi originit. Erota useat arvot pilkulla. Anna protokolla, palvelin ja tarvittaessa portti ilman polkua tai loppukauttaviivaa.

**PowerShell**

```powershell
$env:ANTURIAPI_CORS_ORIGINS = "http://localhost:3000"
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000 --workers 1
```

**Linux**

```bash
ANTURIAPI_CORS_ORIGINS=http://localhost:3000 .venv/bin/python -m uvicorn main:app --host 127.0.0.1 --port 8000 --workers 1
```

Vain GET, POST, PUT ja DELETE ovat sallittuja. JSONia varten sallitaan Content-Type. Tunnistetietoja ei sallita CORS-asetuksissa. Selain tekee tarvittaessa OPTIONS-esikyselyn automaattisesti. PowerShellissä poista asetus komennolla `Remove-Item Env:ANTURIAPI_CORS_ORIGINS` ja käynnistä palvelin uudelleen. Linux-esimerkin asetus koskee vain yhtä käynnistystä.

## 5. Miten tiedostot liittyvät toisiinsa?

Seuraa esimerkiksi vaihetta 2, jossa `POST /anturit/32/mittaukset` saa rungon `{"lampotila":21.4}`.

1. [main.py](main.py) rekisteröi neljä reititintä. Käynnistys avaa tietokannan ja aloittaa [valvonnan](services/valvonta.py) tiedoston [config.py](config.py) aikaväleillä.
2. [schemas.py](schemas.py) rajaa polun tunnuksen ja JSON-rungon. [rajaus.py](rajaus.py) tarkistaa kyselyparametrit ja lukuhakujen aikavälit.
3. [database.py](database.py) antaa reitille yhden SQLModel-istunnon. Kirjoituslukko varataan ennen tilan lukua. [models.py](models.py) kuvaa taulut. [enums.py](enums.py) määrittelee tilat, lähteet ja syyt.
4. [routers/mittaukset.py](routers/mittaukset.py) tarkistaa tilan, tallentaa mittauksen ja päivittää yhteysajan. `flush` antaa mittaustunnuksen. Onnistunut transaktio vahvistetaan ennen 201-vastauksen lähettämistä.
5. [routers/anturit.py](routers/anturit.py) lukee mittaukset ja [routers/lohkot.py](routers/lohkot.py) näyttää lohkon uusimmat tulokset. Molemmat käyttävät [lohkopalvelua](services/lohkot.py) rekisteröinnissä.
6. [routers/tilat.py](routers/tilat.py) vastaanottaa viat ja hallinnan muutokset. [Tilapalvelu](services/tilat.py) tallentaa myös valvonnan havaitsemat viat samoilla säännöillä.

Alkuperäisten rajapintatestien lisäksi testitiedostot `test_lohkot.py`, `test_tilat.py`, `test_valvonta.py`, `test_migraatio.py` ja `test_cors.py` tarkistavat omat kokonaisuutensa. [migraatio.py](migraatio.py) ajetaan erikseen vain vanhaa kantaa siirrettäessä.
