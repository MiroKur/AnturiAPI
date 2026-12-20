# AnturiAPIn tekninen kuvaus

Tässä kuvauksessa käydään läpi, miten AnturiAPI tallentaa mittaukset, hallitsee lohkoja ja seuraa anturien tilaa. [Käyttöohjeessa](../readme.md) ovat asennusohjeet ja esimerkkipyynnöt. [Loppuraportissa](../raportti.md) käsitellään valintojen perustelut, testitulokset ja tekoälyn käyttö. Tekninen kuvaus laadittiin OpenAI Codexin avulla.

## Yksi palvelu ja yhteinen tietokanta

Ratkaisua ohjaa yksi konkreettinen ongelma. Jos anturin tila tarkistetaan ensin ja mittaus tallennetaan myöhemmin erillisenä työnä, toinen pyyntö voi vaihtaa tilan näiden vaiheiden välissä. Siksi tarkistus, mittaus ja viimeisin yhteysaika kuuluvat samaan kirjoitustransaktioon.

| Rakenne | Hyöty | Haitta tässä työssä |
| --- | --- | --- |
| Yksi Python-tiedosto | Pienen kokeen voi lukea alusta loppuun siirtymättä tiedostosta toiseen. | Neljäntoista operaation lisäksi samassa tiedostossa olisi tilakone, valvonta ja tietokannan alustus. Yhteiset säännöt olisivat hankalia löytää. |
| Modulaarinen monoliitti (AnturiAPI) | Reitit, palvelut ja mallit ovat erillään. Tilapalvelu toimii sekä HTTP-pyynnöstä että ajastetusta tarkistuksesta. Yksi SQLite-transaktio kattaa koko muutoksen. | Muutos yhteen osaan vaatii koko palvelun uudelleenkäynnistyksen. SQLite sarjallistaa kirjoittajat. |
| Mikropalvelut | Eri osia voisi ottaa käyttöön ja skaalata toisistaan riippumatta. | Tilanvaihdon ja mittauksen järjestys pitäisi ratkaista palvelurajojen yli. Verkkoviiveet, katkot ja uusinnat lisäisivät virhetilanteita. |

### Miksi SQLModel?

Lähtöversion sqlite3-kyselyistä näki suoraan SQL:n, lukituksen ja paikkamerkit. Kolmen taulun pienessä sovelluksessa se oli selkeä ja vähäriippuvuuksinen ratkaisu. Tässä versiossa SQLModel kokoaa neljän taulun kentät, suhteiden viiteavaimet ja indeksit samaan paikkaan. SQLAlchemyn Session seuraa ladattujen olioiden muutoksia. Haittana ovat uudet riippuvuudet ja tarve ymmärtää, milloin SQL todella suoritetaan. Esimerkiksi SELECT voi laukaista aiempien muutosten automaattisen kirjoituksen.

Kumpikin tapa tukee parametrisoituja kyselyitä ja transaktioita. Kirjaston vaihto ei yksin takaa turvallisuutta tai nopeutta. SQLModelin kyselyihin annetaan arvot erillään SQL-rakenteesta. Vanhan kannan siirrossa käytetään lisäksi sqlite3:n varmistustoimintoa ja suoria, ennalta kirjoitettuja SQL-lauseita. Suorituskyky pitäisi mitata todellisella kuormalla.

[schemas.py](../schemas.py) rajaa asiakkaan kentät Pydanticilla. [models.py](../models.py) kuvaa kannan. Esimerkiksi anturi lähettää vain lämpötilan ja tunnisteensa polussa. Se ei voi antaa mittaushetkeä, lohkoa tai historiarivin lähdettä. [enums.py](../enums.py) määrittelee nimet yhdessä paikassa. SQLAlchemyn Enum tallentaa arvon `virhe`, vaikka Pythonissa käytetään nimeä `Tila.VIRHE`.

## Taulut ja lohkon elinkaari

```mermaid
erDiagram
    LOHKOT ||--|{ ANTURIT : sisältää
    ANTURIT ||--o{ MITTAUKSET : tuottaa
    ANTURIT ||--o{ TILAMUUTOKSET : koskee
    LOHKOT {
        int id PK
        string tunniste UK
    }
    ANTURIT {
        int id PK
        int lohko_id FK
        string tila
        datetime luotu
        datetime viimeisin_yhteys
        datetime valvonta_alkanut
    }
    MITTAUKSET {
        int id PK
        int anturi_id FK
        float lampotila
        datetime aika
    }
    TILAMUUTOKSET {
        int id PK
        int anturi_id FK
        string vanha_tila
        string uusi_tila
        datetime aika
        string lahde
        string syy
    }
```

Kaavio kuvaa loogisia tyyppejä. PK yksilöi rivin, FK viittaa toisen taulun avaimeen ja UK estää saman julkisen lohkotunnisteen toistumisen. UTC-aika tallentuu vakiopituisena ISO 8601 -tekstinä mikrosekunteineen. Aikavyöhyke säilyy lukemisessa. Aikavälihaku käyttää päätepisteet sisältävää BETWEEN-ehtoa. Mittausindeksi alkaa anturitunnuksella ja jatkuu ajalla ja tunnuksella. Jos aikaleimat ovat samat, suurempi tunnus valitsee viimeisimmän mittauksen.

Tehtävänannon mukaan jokainen anturi kuuluu lohkoon ja jokaisessa lohkossa on vähintään yksi anturi. Pakollinen viiteavain varmistaa ensimmäisen suunnan. [Lohkopalvelu](../services/lohkot.py) toteuttaa jälkimmäisen säännön. Suora käsin tehty SQL-lisäys voisi kiertää tämän palvelusäännön.

- `POST /lohkot` luo aina uuden lohkon ja ensimmäisen laitteen. `POST /anturit` voi käyttää jo olemassa olevaa lohkoa. Ristiriidasta tulee 409. Epäonnistuneesta luonnista ei jää tyhjää lohkoa.
- `PUT /anturit/32/lohko` korvaa laitteen koko sijainnin. Sama kohde säilyttää tiedot ennallaan. Uuteen kohteeseen siirrettävä laite on sen ensimmäinen jäsen.
- Kun viimeinen jäsen siirtyy, lähde poistuu samassa transaktiossa. Tyhjän rivin säilyttäminen rikkoisi vähimmäisehdon. Epäaktiivinen rivi edellyttäisi ylimääräisiä suodattimia ja sääntöjä tunnisteen uudelleenkäytölle. Viimeisen siirron estäminen tekisi yksittäisen anturin siirrosta mahdottoman. Automaattinen poisto sallii siirron ja säilyttää ehdon.
- Tunnisteen voi ottaa myöhemmin uudelleen käyttöön. Suhde kertoo nykyisen sijainnin. Vanhan mittauksen sijaintia ei voi päätellä siitä. Sellaiseen hakuun tarvittaisiin erillinen sijaintihistoria tai mittaukselle tallennettu sijainti.

`GET /lohkot/A` pyytää yksittäistä resurssia, joten puuttuva A palauttaa 404:n. `GET /lohkot/A/anturit` on kokoelmahaku, jonka tyhjä tulos on 200 ja `[]`. LEFT JOIN säilyttää uuden anturin vastauksessa. Puuttuva mittaus on `null`, mitattu nolla on luku.

### Kuka vahvistaa muutoksen?

1. FastAPI kutsuu [database.istunto](../database.py)-riippuvuutta ja antaa reitille yhden Sessionin. Kirjoittaja varaa vuoron komennolla `BEGIN IMMEDIATE` ennen ensimmäistä lukua. Toinen kirjoittaja odottaa ja lukee oman vuoronsa alussa tuoreen tilan.
2. Lohkosiirrossa `flush()` antaa uudelle kohteelle id:n. Toinen flush suorittaa laitteen päivityksen ennen vanhan lohkon jäsenten tarkistusta. Molemmat muutokset voidaan vielä perua.
3. Palvelufunktiot eivät kutsu commitia. `database.transaktio` vahvistaa onnistuneen kokonaisuuden tai peruu virheen yhteydessä myös jo suoritetut lauseet. Riippuvuuden `scope="function"` päättää työn ennen HTTP-vastauksen lähettämistä.
4. Sama periaate koskee historian kirjausta. Jos INSERT epäonnistuu, anturin tila ja jakson alku palautuvat ennalleen. Jokaisessa SQLite-yhteydessä käytetään viiteavaimia. RESTRICT estää lapsirivien tahattoman häviämisen. Vain yhden mittauksen voi poistaa API:sta. AUTOINCREMENT estää sen tunnuksen kierrätyksen.

## Tilakone

```mermaid
stateDiagram-v2
    [*] --> normaali
    normaali --> virhe : laite, hallinta tai valvonta
    normaali --> huolto : hallinta
    normaali --> pois_kaytosta : hallinta
    virhe --> huolto : hallinta
    virhe --> normaali : hallinta
    huolto --> normaali : hallinta
    pois_kaytosta --> normaali : hallinta
```

Alkutilasta ei synny historiariviä. Toistuva sama tila ei muuta mitään. Tuntematon tila antaa 422:n, tunnettu mutta kielletty siirtymä 409:n. Hallinnan PUT korvaa yhden kokonaisen aliresurssin, joko tilan tai sijainnin. Saman pyynnön uusinta säilyttää lopputilan. Koko anturin PUT vaatisi myös muita kenttiä. PATCH sopisi paremmin usean valinnaisen ominaisuuden osittaiseen päivitykseen.

Laite ilmoittaa tapahtumasta POST-pyynnöllä. Palvelin määrää lähteen ja syyn. Parit ovat `anturi / yleinen_virhe`, `hallinta / tilanvaihto` ja `valvonta / yhteyskatko`. Vanhoissa riveissä molemmilla on arvo `tuntematon`. Lähde kuvaa käytettyä toimintoa. Lähettäjän henkilöllisyyttä ei varmenneta.

Kaksi peräkkäistä ilmoitusta samasta viasta ja yksi palautus tuottavat kaksi historiariviä, yhden pisteen virhegraafiin ja lopuksi nolla nykyistä vikaa tällä laitteella. Nykytilasuodatus lukee anturia. Graafi hakee siirtymät virheeseen koko historiasta ja säilyttää myös päättyneet viat.

## Hiljaisuuden valvonta

Laskennan alku on myöhempi ajoista `valvonta_alkanut` ja `viimeisin_yhteys`. Jälkimmäinen tarkoittaa viimeisintä hyväksyttyä mittausta ja voi puuttua. Uusi normaali jakso alkaa rekisteröinnissä, vanhan kannan siirrossa ja aidossa palautuksessa. Käynnistys, saman tilan toisto, siirto tai mittauksen poisto eivät aloita jaksoa.

Jos jakso alkaa klo 12.00.00 ja mittaus saapuu klo 12.04.59, valvonta ei kirjaa vikaa klo 12.05.00. Aikaisin mahdollinen havainto on klo 12.09.59. [Tarkistus](../services/valvonta.py) kysyy kirjoituslukon alla, ovatko molemmat ajat vähintään 300 sekuntia vanhoja tai yhteysaika tyhjä ja jakso riittävän pitkä. Näin lukkoa odottanut tarkistus huomioi myös juuri vahvistetun mittauksen. Valvonta koskee vain normaalia tilaa. Myöhäinen mittaus ei kuittaa vikaa.

Lifespan käynnistää yhden asyncio-tehtävän. Se tarkistaa tilanteen heti ja odottaa kierrosten välissä 10 sekuntia. Synkroninen istunto avataan ja suljetaan samassa työntekijäsäikeessä. Tilapäinen tietokantavirhe kirjataan lokiin, ja seuraava yritys odottaa normaalin välin. Sammutuksessa tehtävä perutaan ja käynnissä oleva säietyö odotetaan loppuun ennen yhteyksien vapautusta.

Seisokin aikana ei tehdä tarkistuksia. Jatkettaessa käytetään kannassa olevia aikoja. Havaintoaika voi siksi olla huomattavasti yli 300 sekuntia jakson alusta. Lukon odotus, tarkistusväli ja kuorma vaikuttavat viiveeseen. Hiljaisuus ei kerro, onko vika laitteessa, verkossa vai palvelussa.

## Mahdollinen tuotantoympäristö

Seuraava on suunnitteluesimerkki. Tässä työssä ajetaan paikallinen palvelu, eikä kuvattua infrastruktuuria ole rakennettu.

```mermaid
flowchart TB
    subgraph IoT["Tehtaan IoT-verkko"]
        A[Anturi] --> AP[Tukiasema] --> I[IoT-verkon yhdyskäytävä]
    end
    subgraph Hallinta["Hallintaverkko"]
        B[Hallinnan selain]
    end
    I -->|Mittaukset ja virheet HTTPS| F[Palomuuri]
    B -->|Hallinnan HTTPS-liikenne| F
    subgraph Palvelut["Palvelinverkko"]
        F -->|Sallittu API-yhteys| P[API-palvelu]
        P -->|Luku ja kirjoitus| D[(Tietokanta)]
    end
    P -->|Palvelimen lokit| K[Keskitetty lokikeräys]
    K --> S[SIEM]
```

Jatkokehityksessä TLS suojaisi liikenteen. Palvelu tunnistaisi laitteen esimerkiksi asiakasvarmenteella ja sallisi vain sen omat mittaukset ja vikailmoitukset. Hallintakäyttäjille tarvittaisiin kirjautuminen ja erilliset oikeudet tilan palautukseen, siirtoon ja poistoon. Tietokannan käsittely kuuluisi API-palvelulle. Lokikeräykseen välitettäisiin tarpeelliset tapahtumat ilman tunnistautumissalaisuuksia. SIEM yhdistäisi eri järjestelmien lokit keskitettyä seurantaa varten.

CORS säätelee selaimen oikeutta käyttää vieraan originin vastauksia. Se ei tunnista lähettäjää eikä rajoita palvelinten välisiä yhteyksiä. Saman originin Swagger ei tarvitse sallintaa. Nykyisessä versiossa jokainen palveluun yhteyden saava voi käyttää hallintareittejä. Siksi ohjeen palvelin kuuntelee vain paikallista osoitetta.

## Mittausmäärät ja säilytys

Vuorokaudessa on 86 400 sekuntia. Oletuksella yksi mittaus joka kymmenes sekunti saadaan 86 400 / 10 = 8 640 mittausta laitetta kohti. Laskelma olettaa keskeytymättömän toiminnan. Se ei ole vastaanottorajoitus.

| Antureita | Mittauksia vuorokaudessa | Mittauksia 365 päivässä |
| ---: | ---: | ---: |
| 1 | 8 640 | 3 153 600 |
| 100 | 864 000 | 315 360 000 |

Rivimäärä ei sellaisenaan kerro levytilaa. Mitoituksessa pitäisi mitata myös indeksit, lokit, varmistukset ja kyselyajat. Sadalla anturilla koko vuoden avoin aikahaku voisi olla raskas. Silloin olisi syytä arvioida sivutusta, aikarajattuja koosteita ja kuormituskokeita.

| Taso | Esimerkkikäyttö | Viive, kustannus ja palautus |
| --- | --- | --- |
| Hot | Tuore raakadata, nykytila ja avoimet häiriöt | Nopeasti haettavissa. Indeksit ja jatkuva saatavuus vievät resursseja. |
| Warm | Harvemmin tutkittavat raakajaksot, trendikoosteet ja aiempi tilahistoria | Hieman hitaampi haku voi riittää. Koosteet pienentävät luettavaa määrää, mutta yksittäistä mittausta ei voi palauttaa keskiarvosta. |
| Cold | Harvoin tarvittavat alkuperäisaineistot, valitut historia- ja lokijaksot | Edullisempi säilytys voi vaatia erillisen palautuksen. Avaamiseen kuluva aika ja työ pitää huomioida. |

Raakadataa tarvitaan yksittäisen mittauksen selvittämiseen, koosteita trendeihin, tilahistoriaa laitteiden tapahtumaketjuun ja valvontalokeja palvelun toiminnan tutkimiseen. Niille määriteltäisiin omat pääsyoikeudet ja säilytysajat tehtaan tarpeiden, sopimusten ja soveltuvien velvoitteiden perusteella. Määrittelystä ei seuraa tiettyä lakisääteistä säilytysaikaa.

Arkistointi siirtää harvoin käytetyn aineiston pitkäaikaissäilytykseen. Varmistus mahdollistaa palautumisen vahingosta. Palautuskokeessa varmistus avataan erilliseen ympäristöön, tarkistetaan eheys ja koehakujen tulokset sekä mitataan palautumisaika. Tässä toteutuksessa ei ole automaattista mittausdatan poistoa, säilytystasojen siirtoja tai pilvipalveluja.
