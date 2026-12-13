# AnturiAPI

Tehdashallin anturien rekisteröinti, lämpötilamittaukset ja tilahistoria. Rajapinta käyttää JSONia. Pyyntöjä voi kokeilla suoraan selaimella Swagger UI:ssa.

## 1. Käynnistys

Tarvitset Python 3.13:n, pipin, venv-moduulin ja kirjoitusoikeuden projektikansioon. Pura ZIP ja avaa pääte siinä **AnturiAPI**-kansiossa, jossa näkyvät `main.py` ja `requirements.txt`. SQLite sisältyy Pythoniin. Erillistä tietokantapalvelinta tai ympäristömuuttujia ei tarvita.

### Windows (PowerShell)

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn main:app
```

### Linux ja macOS

```bash
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m uvicorn main:app
```

Jos Debianissa tai Ubuntussa virtuaaliympäristön luonti pysähtyy `ensurepip`-virheeseen, asenna käyttämääsi Python-versiota vastaava venv-paketti (esimerkiksi `python3.13-venv`) ja suorita komennot uudelleen.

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

### Syötteet ja aikahaku

- Anturin tunnus on yksilöllinen positiivinen kokonaisluku. Lohkotunnus on 1–32 merkkiä pitkä. Sallitut merkit ovat A–Z, a–z, 0–9, alaviiva ja yhdysmerkki. Isot ja pienet kirjaimet erotellaan.
- Anna lämpötila JSON-lukuna celsiusasteina. Käytä desimaalipistettä. Esimerkiksi `21.4` ja `21.0` kelpaavat, `21.45` ja merkkijono `"21.4"` hylätään. Myös kokonaisluku `21` tarkoittaa 21,0 astetta.
- `GET /anturit/32` palauttaa enintään kymmenen uusinta mittausta, uusin ensin. `alku` tai `loppu` poistaa lukumäärärajan. Molemmat rajat otetaan mukaan. Myös `GET /virheet` hyväksyy samat aikarajat.
- Anna päivämäärä ja kellonaika aikavyöhykkeen kanssa. Esimerkiksi `Z` tarkoittaa UTC-aikaa. Jos käytät plusmerkkiä suoraan URL-osoitteessa, koodaa se muodossa `%2B`. Swaggerissa voit kirjoittaa kenttään suoraan `+02:00`.
- Kokeile tarkkaa aikahakua kopioimalla yhden tallennetun mittauksen `aika` sekä alku- että loppukenttään ennen mittauksen poistamista.

```http
GET /anturit/32?alku=2026-12-13T00:00:00Z&loppu=2026-12-13T23:59:59.999999Z
```

Virhevastaus sisältää kentän `detail`. Koodi 404 tarkoittaa puuttuvaa anturia tai mittausta, 409 jo käytössä olevaa tunnusta tai virhetilan estämää mittausta ja 422 virheellistä syötettä. Tietokannan käyttöongelma palauttaa 503 ja muu käsitelty tietokantavirhe 500.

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
