# AnturiAPI – ratkaisut ja niiden perustelut

**Tekninen luonnos opiskelijan tarkistettavaksi.** OpenAI ChatGPT (Codex) on tuottanut projektin koodia, testit, kommentteja ja tämän tekstin. [Tekoälyn käyttö ja työn tarkistus](#tekoälyn-käyttö-ja-työn-tarkistus) erittelee työvaiheet. Opiskelijan omat päätökset, tarkistukset ja oppimispohdinta ovat vielä täydennettäviä.

## Lähtökohta

Tehdashallissa anturi tuntee oman tunnuksensa ja mittaa lämpötilaa. Hallinnan käyttäjä tietää, missä anturi sijaitsee. Tämä työnjako määrää myös sen, mitä kumpikin lähettää palvelimelle. Esimerkiksi anturin 32 siirto lohkosta A13_13 lohkoon B1_2 muuttaa yhtä tietokantariviä. Anturi voi jatkaa mittausten lähettämistä samaan osoitteeseen samalla viestillä.

Työ perustuu kurssin AnturiAPI-määrittelyyn. Toteutus kattaa rajapinnan. Graafia varten se palauttaa tapahtumat JSONina. Varsinainen käyttöliittymä ja käyttäjähallinta on rajattu tehtävänannon mukaisesti työn ulkopuolelle. Asennus ja kokeiltava esimerkkiketju ovat tiedostossa [readme.md](readme.md).

### Mitä lähtöversiosta säilytettiin?

Vertailukohta on commit `4f31f49`. Alkuperäiset 15 testiä läpäisivät ajon Python 3.13.5:llä jo ennen muutoksia. Opettajan nelisivuisen määrittelyn näkymiin riittivät nykyiset 11 operaatiota. Taulurakenne, tietokannan sijainti, tilanvaihdon transaktio ja mittausten hakujärjestys säilyivät. Vanha kanta ei tarvitse muunnosta tätä päivitystä varten.

Kaksi kokeilua osoitti, miksi myös kyselyosa tarvitsee tarkistuksen. `?alku=123` tulkittiin Unix-ajaksi. Kirjoitusvirhe `?alk=2026` puolestaan sivuutettiin, jolloin käyttäjä saattoi luulla saaneensa kaikki pyytämänsä mittaukset, vaikka vastaus sisälsi vain kymmenen uusinta. Nyt molemmat palauttavat 422:n. Muita muutoksia ovat rajattava CORS, suomenkieliset virheselitteet, reittikohtaiset OpenAPI-kuvaukset, ajantasaiset riippuvuudet ja laajemmat testit.

## Resurssit ja polut

| Resurssi | Ratkaisun peruste |
| --- | --- |
| Anturi | Laitteella on valmiiksi yksilöllinen tunnus. Hallinta antaa sen luonnin yhteydessä. Samaa tunnusta käytetään polussa, esimerkiksi `/anturit/32`. |
| Lohko | Määrittelyssä lohkolla on tunnus ja vähintään yksi anturi. Tunnus tallennetaan anturille pakollisena kenttänä. Ensimmäinen anturi muodostaa lohkon ja viimeisen siirtyessä pois lohko lakkaa näkymästä. |
| Mittaus | Yhdellä anturilla voi olla useita mittauksia. Tallennus kohdistuu tiettyyn anturiin. Palvelin antaa mittaukselle oman yksilöllisen tunnuksen, jolla sen voi poistaa muita mittauksia muuttamatta. |
| Tilamuutos | Jokaiselle siirtymälle tallennetaan anturin tunnus, vanha ja uusi tila sekä aika. Alustaminen normaalitilaan ei vielä ole tilanvaihto. |
| Virhe | Virheen alku on tilamuutos, jonka uusi tila on `virhe`. Graafin aineisto saadaan suoraan tilahistoriasta ilman rinnakkaista tapahtumataulua. |

Polkujen monikolliset substantiivit nimeävät resurssit. HTTP-metodi kertoo toiminnon. Esimerkiksi `POST /anturit/32/mittaukset` luo uuden mittauksen ja palauttaa koodin 201. Sama lämpötila voi toistua kahdessa erillisessä mittauksessa. `DELETE /mittaukset/7` poistaa ainoastaan mittauksen 7 ja palauttaa sen tiedot koodilla 200. Näin asiakas voi tarkistaa, mitä poistettiin.

`PUT` sopii yksittäisen lohko- tai tila-arvon korvaamiseen. Kun hallinta lähettää saman tilan kahdesti, lopputulos pysyy samana ja historiaan syntyy enintään yksi muutos. Anturin omalle virheilmoitukselle on erillinen `POST /anturit/{anturi_id}/virheet`. Se hyväksyy vain arvon `virhe` ja palauttaa anturin nykytilan koodilla 200 myös uusintapyynnölle. Vain hallintareitillä voidaan palauttaa normaalitila. Koska kutsujia ei tunnisteta, palvelin ei vielä pysty estämään laitetta kutsumasta hallintareittiä. Tuotantokäyttö edellyttäisi käyttöoikeuksien tarkistamista.

`GET /anturit?tila=virhe` näyttää tällä hetkellä vialliset anturit. `GET /virheet` näyttää myös aiemmat virheet, joista anturi on jo palautunut. Graafissa x-akselille voi sijoittaa ajan ja y-akselille anturin tunnuksen. Kyselyparametrit rajaavat tulosta ilman uutta polkua jokaiselle suodatukselle.

## Rakenne ja tietokanta

FastAPI muodostaa pyyntö- ja vastausmallien perusteella OpenAPI-kuvauksen ja Swagger-kokeilunäkymän. Pydantic tarkastaa muun muassa tunnukset, lämpötilan ja sallitut tilat. Uvicorn vastaanottaa HTTP-pyynnöt ja välittää ne sovellukselle. Pythonin unittest suorittaa testit. FastAPIn TestClient välittää pyynnöt suoraan sovellukselle. Sen toteutus tulee Starlettesta, joka käyttää tässä versiossa httpx2-kirjastoa.

| Tiedosto | Vastuu |
| --- | --- |
| `main.py` | Sovelluksen käynnistys, CORS, reitittimien yhdistäminen ja yhteiset virhevastaukset |
| `models.py` | Syötteet, rajoitukset ja ulos palautettavat tietomallit |
| `database.py` | SQLite-taulut, indeksit, yhteydet, transaktiot, aikaleima ja yhteinen anturihaku |
| `rajaus.py` | Mittaus- ja virhehakujen yhteinen aikavälitarkistus |
| `routers/anturit.py` | Anturin luonti, haut ja lohkon vaihto |
| `routers/mittaukset.py` | Mittauksen lisäys ja poisto |
| `routers/tilat.py` | Tilanvaihto, virheilmoitus, historia ja graafin aineisto |
| `test_api.py` | Automaattiset rajapintatestit |
| `test_cors.py` | Originien, metodien ja otsikoiden tarkistus |

SQLite toimii tiedostossa ilman erillistä palvelinta. Pythonin sqlite3-moduuli riittää kolmen taulun käsittelyyn. SQL-kyselyiden parametrit välitetään kysymysmerkkien kautta. Virhehaussa SQL-tekstiin liitetään vain ohjelmassa määriteltyjä ehtoja. Anturin tunnus ja aikarajat välitetään erikseen arvoina.

Taulujen `mittaukset` ja `tilamuutokset` viiteavaimet osoittavat taulun `anturit` pääavaimeen. Viiteavainten tarkistus kytketään päälle jokaisessa yhteydessä. Mittaus-ID käyttää AUTOINCREMENT-määritystä, jotta poistettua tunnusta ei anneta uudelle mittaukselle. Vanhan poistopyynnön uusiminen ei siten vahingossa poista uutta tulosta.

Lohkohaussa alikysely valitsee kullekin anturille uusimman mittauksen tunnuksen. LEFT JOIN säilyttää vastauksessa myös juuri rekisteröidyn anturin, jolla ei vielä ole mittauksia. Silloin `viimeisin_mittaus` on `null`. Indeksi sarakkeille `anturi_id, aika, id` tukee uusimman tuloksen hakua. Sama indeksi palvelee yhden anturin aikavälihakua. Jos aikaleimat ovat samat, tunnus ratkaisee järjestyksen.

### Taulujen suhteet ja eheys

```text
anturit.id (PK) ──┬──< mittaukset.anturi_id (FK)     oma avain mittaukset.id
                  └──< tilamuutokset.anturi_id (FK)  oma avain tilamuutokset.id
```

Pääavain (Primary Key, PK) yksilöi rivin. Viiteavain (Foreign Key, FK) sitoo mittauksen tai muutoksen yhteen anturiin. Yhdellä anturilla voi olla nollasta moneen kummankin taulun riviä. Pelkkä aika ei kelpaisi pääavaimeksi, koska kahdella mittauksella voi olla sama aika. Samasta syystä myös järjestyksessä käytetään toisena perusteena tunnusta.

`NOT NULL` tekee esimerkiksi lohkosta pakollisen. `CHECK` rajaa anturin tilan ja estää historiarivin, jolla uusi ja vanha tila olisivat samat. Tarkka lohkon kirjoitusasu ja lämpötilan tarkkuus tarkistetaan sovelluksessa. Kannan suora muokkaaminen kiertäisi nämä tarkistukset. Indeksit nopeuttavat lukemista, mutta vievät levytilaa ja lisäävät työtä tallennettaessa. Esimerkiksi `virhe_idx` alkaa uudesta tilasta, koska koko hallin vikahaku ei yleensä rajoitu tiettyyn anturiin.

Työsuunnitelmassa pohdittiin myös huoltotilaa. Nykyinen laite tuntee vain yleisen virheen. Kolmas tila vaatisi päätöksen siitä, kuka sen asettaa, saako silloin mitata ja mikä lasketaan viaksi graafissa. Mittausten puuttuminen ilmaistaan siksi erikseen arvolla `null`. Myös nolla astetta voi olla oikea mittaustulos.

## Mittaus, aika ja virhetilanteet

Palvelin lisää vastaanottoajan UTC-ajassa. Valinta yksinkertaistaa laitteen viestiä ja tekee eri anturien ajat vertailukelpoisiksi. Verkkoviiveen takia aika voi poiketa todellisesta mittaushetkestä. Jos laite myöhemmin lähettää vanhoja mittauksia erissä, tarvitaan erillinen laitteen mittausaika.

Tietokannassa ajat ovat samanpituisia ISO 8601 -merkkijonoja mikrosekuntien tarkkuudella. Myös haun rajat muunnetaan UTC-aikaan ennen vertailua. Ilman rajoja anturin tiedoista näytetään kymmenen uusinta mittausta. Aikarajauksella haetaan kaikki väliin kuuluvat mittaukset rajat mukaan lukien. Laajassa tuotantokäytössä pitkät aikavälit kannattaisi sivuttaa.

Lämpötila tallennetaan lukuna. Palvelin hylkää esimerkiksi arvon 21,45 °C, koska pyöristäminen peittäisi virheen lähettävässä laitteessa. Alin sallittu kymmenesosa on −273,1 °C. Puuttuva anturi aiheuttaa vastauksen 404 ja virhetilaan lähetetty muuten kelvollinen mittaus vastauksen 409. Jälkimmäisessä tapauksessa ongelma on resurssin nykytilassa. Virheellinen mittaus itsessään aiheuttaa vastauksen 422.

Nykytila tallennetaan anturille, jotta anturilista voidaan suodattaa suoraan. Tilan päivitys ja historiarivin lisäys kuuluvat samaan transaktioon. SQLite varaa kirjoitusvuoron komennolla `BEGIN IMMEDIATE` jo ennen nykytilan tarkistamista. Jos toinen ilmoitus saapuu samalla hetkellä, se lukee ensimmäisen tallentaman tilan oman vuoronsa alussa. Tämä estää saman siirtymän kirjaamisen kahdesti. Myös mittauksen hyväksyntä ja tallennus tehdään yhden kirjoitusvuoron aikana. Ratkaisu sopii harjoitustyöhön, mutta SQLite käsittelee kirjoittajat vuorotellen, mikä rajoittaa samanaikaista kuormaa.

### Pyynnön rajat ja virheen käsittely

Syötemallit perivät `Syote`-luokan. Sen `strict=True` estää merkkijonon tulkitsemisen JSON-luvuksi ja `extra="forbid"` estää esimerkiksi tilan syöttämisen rekisteröinnissä. Polku ja kyselyosa tulevat HTTP:ssä tekstinä, joten niiden tunnukset tarkistetaan numeromerkeiksi ennen kokonaislukumuunnosta. Vastausmalli sallii palvelimen lisäämät tiedot, kuten mittausajan. Erilliset mallit vaativat ylläpitoa, mutta yhdellä yhteisellä mallilla asiakkaan ja palvelimen vastuulla olevat kentät sekoittuisivat.

`Depends` antaa FastAPIn ajaa tarkistuksen ennen reittiä. `vain_parametrit` tunnistaa ylimääräiset tai kahdesti annetut nimet. `aikavali` tarkistaa rajojen järjestyksen ja muuntaa ne tietokannan muotoon. Tarkka aikamuoto estää sekuntien murto-osien hiljaisen katkaisun. Vaihtoehto olisi hyväksyä myös Unix-aikoja, jos laitteet lähettäisivät itse aikaleimansa. Silloin olisi sovittava, tarkoittaako luku sekunteja vai millisekunteja.

Käsittely katkeaa `HTTPException`-poikkeukseen, kun tunnettu ehto estää pyynnön. Jos poikkeus lähtee `with`-lohkosta, SQLite peruu keskeneräisen työn (rollback). Onnistuneesta lohkosta poistuttaessa se vahvistaa muutokset (commit). `finally` sulkee yhteyden kummassakin tapauksessa. Erilliset vahvistukset helpottaisivat toisistaan riippumattomien töiden suorittamista, mutta tässä ne voisivat jättää nykytilan ja historian ristiriitaan.

FastAPI ohjaa syötevirheet yhteiseen 422-käsittelijään. SQLiten lukitus tai yhteyden avausongelma voi olla tilapäinen (503). Ohjelmavirhe, esimerkiksi virheellinen SQL-lause, vaatii yleensä korjauksen (500). Asiakas saa JSON-selitteen, tekninen syy jää palvelimen lokiin. Jos tietokantaa ei saada alustettua käynnistyksessä, palvelu ei ala vastaanottaa pyyntöjä. Tällöin vika selvitetään käynnistyslokista. Automaattinen POST-pyynnön uusinta olisi riskialtis, koska asiakas ei aina tiedä, ehtikö alkuperäinen mittaus tallentua.

## Vaihtoehdot ja valintojen seuraukset

Ratkaisuja ohjasivat etenkin kolme vaatimusta. Ohjelman pitää käynnistyä ilman tietokantapalvelinta, rajapintaa pitää voida kokeilla selaimella ja samaa anturia on voitava tarkastella sekä nykytilan että historian perusteella.

| Valinta | Miksi se sopii tähän työhön? | Milloin vaihtoehto olisi parempi? |
| --- | --- | --- |
| FastAPI ja Pydantic | Sama kenttämäärittely tarkastaa syötteen ja kuvaa sen Swaggerissa. Lämpötilan sallittu tarkkuus näkyy asiakkaalle. | Flask sopisi esimerkiksi olemassa olevaan Flask-palveluun, jossa validointi ja OpenAPI-kuvaukset on jo järjestetty. |
| Yksi sovellus ja kolme reititintä | Tilan tarkistus ja mittauksen tallennus käyttävät samaa paikallista transaktiota. Eri resurssien käsittely löytyy silti omista tiedostoistaan. | Erillistä vastaanottopalvelua voisi harkita, jos mittausliikenne pitäisi skaalata hallinnasta riippumatta. Samalla pitäisi ratkaista, missä järjestyksessä tilamuutokset ja mittaukset käsitellään. |
| SQLite ja suorat SQL-kyselyt | SQLite on tehtävänannon vaatimus relaatiokannalle. Sen sisällä valinta koskee käyttötapaa. Kolmen taulun kyselyt, liitokset ja lukitus näkyvät suoraan sqlite3-koodissa. | SQLModel vähentäisi muunnoksia SQL-riveistä Python-olioiksi, jos tauluja ja toistuvia tallennustoimintoja tulisi lisää. |
| Lohko anturin kenttänä | Lohkolla ei ole muita ominaisuuksia. Siirto onnistuu yhdellä päivityksellä eikä tyhjiä lohkoja jää jäljelle. | Oma lohkotaulu auttaisi hallitsemaan hälytysrajoja ja ehkäisemään kirjoitusvirheellä syntyviä uusia lohkoja. Mittaushetken lohkon selvittäminen vaatisi myös sijaintihistorian tai lohkon tallentamisen mittaukselle. |
| Erilliset PUT-polut lohkolle ja tilalle | Kumpikin pyyntö korvaa yhden kokonaisen arvon. Sallitut syötteet ovat lyhyitä ja tilanvaihdon historiakirjaus löytyy samasta paikasta. | Yhteinen PATCH sopisi tilanteeseen, jossa käyttäjän pitäisi muuttaa lohko ja tila yhdellä kertaa siten, että molemmat onnistuvat tai kumpikaan ei muutu. |
| Nykytila ja historiataulu | Nykyiset viat saa yhdellä suodatuksella. Historiasta voidaan lukea myös jo päättyneet viat. Hinta on kahden kirjoituksen pitäminen yhtenä transaktiona. | Pelkkä tapahtumahistoria poistaisi päällekkäisen tiedon. Silloin viimeisin tila pitäisi johtaa tapahtumista ja uuden anturin oletustila käsitellä erikseen. |
| LEFT JOIN ja uusin mittaus | Anturi ilman mittauksia näkyy heti. Yksi kysely hakee koko lohkon tiedot ilman erillistä tietokantakutsua jokaista anturia kohti. | INNER JOIN sopisi näkymään, jossa halutaan tarkoituksella näyttää vain ainakin yhden tuloksen lähettäneet laitteet. |
| Lämpötila REAL-lukuna | Rajapinnan JSON-luku siirtyy suoraan tietokantaan. Arvo tarkastetaan ennen tallennusta, ja se näytetään sellaisenaan. | Kokonaislukuna tallennetut asteen kymmenesosat, esimerkiksi 214, helpottaisivat täsmällistä summalaskentaa. Tällöin muunnos takaisin asteiksi pitäisi tehdä jokaisessa vastauksessa. |

### Yhteys kurssin esimerkkeihin

[KirjaAPI](https://github.com/MiroKur/Backend-kurssi/tree/6abdcee356c889a2d73d06d8ee0e54cfdc16a0df/loppuharjoitus/app) ja [BandAPI](https://github.com/MiroKur/Backend-kurssi/tree/6abdcee356c889a2d73d06d8ee0e54cfdc16a0df/harjoitukset/Bandapi) käyttävät [opettajan harjoitusten](https://github.com/Juho-courses/backendohjelmointi-tvt/tree/07b3e6bde7b2ad29e2600a189946b1630bd6eeeb/harjoitukset) tavoin käynnistyksen `lifespan`-funktiota, reitittimiä ja SQLModelia. AnturiAPI säilyttää kaksi ensimmäistä ratkaisua. Kurssin tietokantaistunnon sijasta kirjoitusvuoro näkyy suoraan `yhteys(kirjoitus=True)`-kutsussa. SQLModelillakin voi käyttää transaktioita. Vaihto vaatisi nykyisten kyselyiden ja lukituksen sovittamisen istuntoihin ilman uutta käyttäjälle näkyvää hyötyä.

Kyseessä on modulaarinen monoliitti. Yksi prosessi riittää paikalliseen ajoon ja yhteinen tietokanta helpottaa eheystarkistuksia. Vastaavasti yhden osan päivitys käynnistää koko sovelluksen uudelleen. Mikropalvelut voisivat auttaa itsenäisessä käyttöönotossa, mutta verkkovirheet ja palvelujen välinen tiedonsiirto lisäisivät vikatilanteita. Muutaman reitin kokeilussa yksi tiedosto olisi nopea lukea. Tässä APIRouter jakaa 11 operaatiota tarkoituksen mukaan. Kutsun seuraaminen vaatii siirtymisen tiedostosta toiseen, joten [käyttöohjeessa](readme.md) seurataan yksi pyyntö alusta loppuun.

FastAPIn etu on tyyppivihjeistä syntyvä dokumentaatio. Haittana on se, että osa toiminnasta tapahtuu ennen omaa reittikoodia. Esimerkiksi 422 voi syntyä, vaikka reittiin asetettuun keskeytyskohtaan ei päästä. Flaskissa tämän työn voisi tehdä itse tai lisäosilla. SQLite sopii paikalliseen ajoon ja on määrittelyssä vaadittu relaatiokanta. Jos tehtävärajaus muuttuisi ja useat palvelimet kirjoittaisivat paljon samanaikaisesti, palvelinpohjainen PostgreSQL olisi harkittava vaihtoehto.

### Miksi samaa arvoa käsitellään eri tavoin?

Jos laite lähettää 21,4 °C kahdesti, kyse voi olla kahdesta aidosta mittauksesta. Palvelin tallentaa molemmat. Jos laite ilmoittaa virheestä kahdesti käymättä välillä normaalitilassa, kyse on edelleen yhdestä vikatilanteesta. Siksi vain tilanvaihdossa on aikainen paluu saman arvon kohdalla. Mikäli verkon uusintalähetys pitäisi erottaa aidosta toisesta mittauksesta, laitteen tulisi lähettää jokaiselle mittaukselle pysyvä viestitunnus.

## CORS ja tietoturvan rajat

Origin määräytyy protokollasta, palvelimesta ja portista. Esimerkiksi `http://localhost:3000` ja `http://127.0.0.1:3000` ovat eri origineja. Swagger käyttää API:n omaa originia. Tyhjä sallittujen lista riittää normaaliin käyttöön. Vaihtoehtona olisi jättää CORS-väliohjelmisto kokonaan pois, jos erilliselle selainasiakkaalle ei olisi koskaan tarvetta. Nyt tarkat originit voidaan määrittää ympäristömuuttujalla `ANTURIAPI_CORS_ORIGINS` ennen käynnistystä.

Selaimen OPTIONS-esikysely tarkistaa originin, metodin ja otsikot. Sallittuja ovat GET, POST, PUT ja DELETE. Content-Type mahdollistaa JSONin. Starlette sallii lisäksi selaimen tavanomaiset turvallisiksi luokitellut otsikot. Evästeiden käyttöä vieraan originin tunnistetietoina ei sallita. Esikyselyn 200 tai 400 on väliohjelmiston oma protokollavastaus. Resurssien viestit ovat JSONia.

CORS rajoittaa selainta. Esimerkiksi suora HTTP-asiakas voi tehdä poistopyynnön tai kutsua hallintaa. Ilman tunnistautumista palvelin ei voi todentaa, kuka todella palautti anturin normaaliksi. Siksi palvelu sidotaan paikalliseen osoitteeseen. Jos järjestelmä avataan verkkoon, tarvitaan salattu yhteys, laitekohtaiset tunnisteet ja hallintakäyttäjien oikeuksien tarkistus. Laite saisi kirjoittaa vain omia havaintojaan. Lisäksi tarvittaisiin valvonta, varmuuskopiot ja kuormarajat.

## Testaus ja versionhallinta

Testit käyttävät väliaikaisia tiedostoja, jolloin myös tietokannan uudelleenavaus tulee testatuksi. Pelkkä muistissa oleva kanta ei jäljittelisi tiedoston säilymistä uusilla yhteyksillä. TestClient käyttää oikeita FastAPI-reittejä ja SQLiteä, mutta ohittaa verkkopalvelimen. Siksi käyttö tarkistettiin lisäksi Uvicornilla ja selaimella. Pelkkä käsin testaaminen on kätevää yksittäisen viestin tutkinnassa, mutta samalla tarkkuudella toistettavat aikarajat ja rinnakkaiset kutsut on helpompi toteuttaa automaattisesti.

Git-historia jatkuu lähtöversiosta. Työvaiheet on erotettu omiksi muutoksikseen, jotta esimerkiksi CORS-ratkaisun voi katselmoida erikseen. Muutokset voi tarkistaa komennoilla `git log --oneline 4f31f49..HEAD` ja `git diff 4f31f49..HEAD`. Yksi arkisto olisi helppo siirtää, mutta siitä ei näkisi ratkaisujen kehitystä. Virtuaaliympäristö, paikalliset kannat ja ympäristöasetukset on rajattu versionhallinnan ulkopuolelle. `requirements.txt` on tehty puhtaasta Python 3.13 -ympäristöstä komennolla `python -m pip freeze`. Lukitut versiot helpottavat toistoa, mutta päivitykset on testattava erikseen.

## Kaksi tarkistettavaa havaintoa

Nykytilan ja tapahtumahistorian ero näkyy selvästi yhdellä kokeella. Kun anturi ilmoittaa saman vian kahdesti ja hallinta palauttaa sen toimintaan, tilahistoriassa pitää olla kaksi muutosta, graafissa yksi virhe ja nykyhetken virhelistalla nolla anturia. Pelkkä anturin tilakenttä ei vastaa kysymykseen siitä, milloin vika alkoi. Jokaisen saapuneen viestin laskeminen puolestaan liioittelisi vikojen määrää.

Toinen käytännön havainto liittyy tietokannan päivityksiin. Vaikka kumpikin SQL-lause olisi erikseen oikein, historiarivin lisäys voi epäonnistua tilan päivityksen jälkeen. Testissä lisäys keskeytettiin tarkoituksella tietokannan liipaisimella. Vanhan tilan säilyminen osoitti, miksi molemmat lauseet kannattaa suorittaa samassa transaktiossa.

## Tekoälyn käyttö ja työn tarkistus

OpenAI ChatGPT:tä (Codex) käytettiin sekä aikaisemmassa toteutuksessa että tässä jatkotyössä. Tekoäly tuotti lähtöversion Python- ja SQL-koodia, testit, kommentteja, työsuunnitelman sekä käyttöohjeen ja raportin tekstiä. Se osallistui myös resurssien, polkujen, viestien ja tietokannan suunnitteluun. Tavoitteena oli tehdä yhteen sovitettavista kurssiaiheista toimiva kokonaisuus ja havaita virhetilanteita, joita pelkillä onnistuneilla pyynnöillä ei huomaisi.

Jatkovaiheessa Codex tutki lähtöversion ja kurssiesimerkit, teki paikalliseen työhaaraan muutoksia käyttäjän vaatimuslistan perusteella ja vertasi niitä tämän jälkeen saapuneeseen työsuunnitelmaan ja opettajan PDF:ään. Se toteutti CORS-asetukset, korjasi validointia ja virhevastauksia, täsmensi OpenAPI-tietoja, päivitti riippuvuudet, kirjoitti lisää testejä ja dokumentaatiota sekä teki Git-commitit. Tämäkin seloste on tekoälyn kirjoittama luonnos.

### Codexin suorittamat tarkistukset

- Linuxissa käytettiin Python 3.13.5:tä. Aluksi ajettiin 15 lähtöversion testiä. Laajennetussa sarjassa 23 rajapinta- ja tietokantatestiä sekä neljä CORS-testiä menivät läpi. Testit voi toistaa [käyttöohjeen](readme.md) komennoilla.
- Testikoneen Pythonista puuttui venv-moduulin tarvitsema ensurepip. Puhtaat testiympäristöt luotiin siksi uv-työkalulla käyttäen järjestelmän Python 3.13 -tulkkia ja `--seed`-valintaa. Paketit asennettiin pipillä tiedostosta `requirements.txt`. `pip check` ei havainnut riippuvuusvirheitä, ja uusi `pip freeze` vastasi tiedostoa.
- Chromiumissa avattiin Uvicornin tarjoama `http://127.0.0.1:8000/docs`. Testiselaimen profiiliin lisättiin ympäristön varmenteet, jotta Swaggerin verkkotiedostot latautuivat. Sivu näytti 11 operaatiota. Swaggerin kautta tehty anturin luonti palautti 201. Palvelin sammutettiin ja käynnistettiin uudelleen samalla testikannalla. Anturi löytyi edelleen.
- Erillisessä tarkistuksessa verrattiin käyttöohjeen reittitaulukkoa OpenAPI-kuvaukseen sekä kuutta JSON-esimerkkiä oikeisiin pyyntöihin ja vastauksiin. Aika ja mittaustunnus järjestettiin esimerkkien mukaisiksi. PDF:n ensimmäisen sivun seitsemän anturia haettiin oikeista kolmesta lohkosta.
- Windowsin komentojen suoritusta, fyysisiä Raspberry Pi -laitteita ja pitkäkestoista kuormaa ei testattu.

### Mitä opiskelijan pitää vielä tarkistaa?

Sama tekoäly kirjoitti koodin ja testejä. Sama väärä tulkinta voi siis toistua molemmissa. Tarkista erikseen esimerkiksi se, että graafiin kuuluu virheen alkamishetki ja että mittausajan lähteeksi sopii palvelimen kello. Toista asennus ja kokeile käyttöohjeen esimerkkiä itse. Seuraa yhtä mittausta ja yhtä tilamuutosta koodissa. Perustele valinnat ja niiden haitat omin sanoin. Tarkista myös, että seloste kattaa kaiken itse käyttämäsi tekoälyavun.

## Vaatimusten tarkistus

Vertailu perustuu opettajan `anturiAPI-spec.pdf`-tiedoston sivuihin 1–4. Sivunumero kertoo vaatimuksen lähteen. CORS ja tarkemmat validointisäännöt ovat täydentäviä tarkistuksia. Testin lyhyt nimi viittaa `test_api.py`-tiedoston `test_`-alkuiseen metodiin, ellei muuta mainita.

| Vaatimus | Toteutustapa | Tiedosto | Testattu | Tulos |
| --- | --- | --- | --- | --- |
| 1 · Yksilöllinen tunnus, pakollinen lohko | Anturin pääavain, pakollinen lohko ja oletustila | `models.py`, `database.py` | `tunnus_ja_lohko` | Hyväksytty, toisto 409 |
| 1 · Vähintään yksi anturi lohkossa | Lohkot muodostuvat anturien lohkotunnuksista | `routers/anturit.py` | PDF-kuvan koe ja viimeisen anturin siirto | 7 anturia, 3 lohkoa. Tyhjän haku palautti [] |
| 1 · Celsius yhden desimaalin tarkkuudella, laite ei tiedä lohkoa | POST mittauksiin, vain lämpötila rungossa | `models.py`, `routers/mittaukset.py` | `mittausten_validointi`, `ylimaaraiset_kentat` | Hyväksytty, liian tarkka arvo 422 |
| 2 · Anturi ilmoittaa yleisestä virheestä | POST virheisiin sallii vain arvon virhe | `models.py`, `routers/tilat.py` | `virhetila_ja_palautus` | Laitteen oma palautus 422 |
| 2 · Vialliselta anturilta ei mittauksia | Tila luetaan ennen tallennusta | `routers/mittaukset.py` | `virhetila_ja_palautus` | 409, ei uutta riviä |
| 2 · Hallinta lisää anturin | POST /anturit | `routers/anturit.py` | `setUp` ja Swagger | 201, tila normaali |
| 2 · Hallinta vaihtaa tilan | PUT tila-alireittiin | `routers/tilat.py` | `uusi_vika_palautuksen_jalkeen` | Molemmat suunnat toimivat |
| 2 · Hallinta siirtää anturin | PUT lohko-alireittiin | `routers/anturit.py` | `lohko_ja_siirto` | Aiempi mittaus säilyi |
| 2 · Yhden tuloksen poisto | DELETE mittauksen omalla tunnuksella | `routers/mittaukset.py` | `mittauksen_poisto` | Anturi säilyi, uusinta 404 |
| 2 · Kaikki anturit ja nykytilasuodatus | GET /anturit, valinnainen tila | `routers/anturit.py` | `ylimaaraiset_kentat`, `virhetila_ja_palautus` | Tunnus, lohko ja tila oikein |
| 2 · Lohkon anturit ja viimeisin mittaus aikoineen | LEFT JOIN ja LIMIT 1 | `routers/anturit.py` | `lohko_ja_siirto` | Nolla ja puuttuva mittaus erottuvat |
| 2 · Anturin tiedot ja 10 uusinta tulosta | GET anturitunnuksella, LIMIT 10 | `routers/anturit.py` | `kymmenen_uusinta_ja_aikavali` | 12:sta palautui 10 uusinta |
| 2 · Mittaukset aikavälillä | Aikarajat UTC-aikaan ja BETWEEN | `rajaus.py`, `routers/anturit.py` | `aikavyohyke`, `kymmenen_uusinta_ja_aikavali` | Rajat mukana, laajalla välillä kaikki 12 |
| 2 · Kaikki tilamuutokset aikoineen | Vanha ja uusi tila, aika ja anturi | `routers/tilat.py` | `virhetila_ja_palautus`, `samanaikaiset_ilmoitukset` | Kahdeksan yhtäaikaista ilmoitusta tuotti yhden muutoksen |
| 2 · Virhegraafin aineisto | GET /virheet, valinnainen anturi ja aikaväli | `routers/tilat.py` | `graafin_rajaukset`, `uusi_vika_palautuksen_jalkeen` | Vain vikojen alut, myös päättyneistä vioista |
| 2–3 · Yksi modulaarinen JSON-rajapinta ja HTTP-metodit | Kolme APIRouteria, pyyntö- ja vastausmallit | `main.py`, `models.py`, `routers/` | OpenAPI ja käyttöohjeen esimerkit | 11 operaatiota ja 6 JSON-esimerkkiä tarkistettu |
| 3 · Virheensieto | Syötteiden tarkistus, poikkeuskäsittelijät ja rollback | `main.py`, `database.py` | 404-, 409-, 422-, 500- ja 503-kokeet | Epäonnistunut historiakirjaus perui myös tilan |
| 3 · Interaktiivinen dokumentaatio ja mallit | Swagger UI ja OpenAPI | `main.py`, `models.py` | `dokumentaatio` ja Chromium | Toimiva POST selaimesta |
| 3–4 · Asennus, Python 3.13 ja SQLite ilman erillistä palvelinta | Paikallinen tiedosto, pip-asennus | `readme.md`, `requirements.txt`, `database.py` | Linux, uusi ympäristö ja uudelleenkäynnistys | Toimii Linuxissa, Windows tarkistamatta |
| 3 · Versionhallinta ja tiedostot | Git-historia, ei ympäristöä tai kantaa mukana | `.gitignore`, projektin juuri | git log ja git ls-files | Yli kaksi committia, ei paketteja tai paikallista kantaa |
| 3–4 · Perustelut, oppiminen ja tekoälyn käyttö | Tekninen raportti ja opiskelijan täydennys | `raportti.md` | Tekstin tarkistus | Omakohtainen osuus kesken |
| 4 · Vain taustapalvelu | Ei erillistä käyttöliittymää tai käyttäjähallintaa | `main.py`, `routers/` | Reitti- ja tiedostoluettelo | Rajaus toteutuu |
| 4 · Yksityisen GitHub-palautuksen lukuoikeus | Tarkista opettajan pääsy ennen palautusta | GitHubin käyttöoikeudet | GitHubin oikeustarkistus työn aikana | Käyttäjällä juhosa ei ollut oikeutta tarkistushetkellä |
| Lisäkoe · CORS | Originien sallintalista ja rajatut metodit | `main.py`, `test_cors.py` | Neljä testiä | Sallittu esikysely 200, hylätty 400 |

## Oppimispohdinta – luonnos opiskelijan täydennettäväksi

Kirjoita lopullinen raportti ja tekoälyseloste omin sanoin. Korvaa kysymykset omilla havainnoillasi.

1. Minkä ratkaisun valitsit itse? Mitä vaihtoehtoa harkitsit ja mikä vaikutti päätökseesi?
2. Mitä odotit tapahtuvan, kun lähetit saman virheen kahdesti? Mitä itse havaitsit historiassa, graafin aineistossa ja nykytilassa?
3. Miten selität `BEGIN IMMEDIATE`-komennon ja rollbackin merkityksen omalla esimerkillä?
4. Minkä jatkokysymyksen esitit tekoälylle? Mitä tarkistit itse, paljonko aikaa käytit ja mitä muutit tuloksen perusteella?
5. Mitä opit ja mikä jäi vielä epäselväksi?
