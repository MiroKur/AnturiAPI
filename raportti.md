# AnturiAPI – ratkaisut ja niiden perustelut

## Lähtökohta

Tehdashallissa anturi tuntee oman tunnuksensa ja mittaa lämpötilaa. Hallinnan käyttäjä tietää, missä anturi sijaitsee. Tämä työnjako määrää myös sen, mitä kumpikin lähettää palvelimelle. Esimerkiksi anturin 32 siirto lohkosta A13_13 lohkoon B1_2 muuttaa yhtä tietokantariviä. Anturi voi jatkaa mittausten lähettämistä samaan osoitteeseen samalla viestillä.

Työ perustuu kurssin AnturiAPI-määrittelyyn. Toteutus kattaa rajapinnan. Graafia varten se palauttaa tapahtumat JSONina. Varsinainen käyttöliittymä ja käyttäjähallinta on rajattu tehtävänannon mukaisesti työn ulkopuolelle. Asennus ja kokeiltava esimerkkiketju ovat tiedostossa [readme.md](readme.md).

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

FastAPI muodostaa pyyntö- ja vastausmallien perusteella OpenAPI-kuvauksen ja Swagger-kokeilunäkymän. Pydantic tarkastaa muun muassa tunnukset, lämpötilan ja sallitut tilat. Uvicorn vastaanottaa HTTP-pyynnöt ja välittää ne sovellukselle. Testit käyttävät Pythonin unittest-kirjastoa ja FastAPIn TestClient-asiakasta, jonka HTTP-pyynnöt perustuvat HTTPX:ään.

| Tiedosto | Vastuu |
| --- | --- |
| `main.py` | Sovelluksen käynnistys, reitittimien yhdistäminen ja yhteiset virhevastaukset |
| `models.py` | Syötteet, rajoitukset ja ulos palautettavat tietomallit |
| `database.py` | SQLite-taulut, indeksit, yhteydet, transaktiot, aikaleima ja yhteinen anturihaku |
| `rajaus.py` | Mittaus- ja virhehakujen yhteinen aikavälitarkistus |
| `routers/anturit.py` | Anturin luonti, haut ja lohkon vaihto |
| `routers/mittaukset.py` | Mittauksen lisäys ja poisto |
| `routers/tilat.py` | Tilanvaihto, virheilmoitus, historia ja graafin aineisto |
| `test_api.py` | Automaattiset rajapintatestit |

SQLite toimii tiedostossa ilman erillistä palvelinta. Pythonin sqlite3-moduuli riittää kolmen taulun käsittelyyn. SQL-kyselyiden parametrit välitetään kysymysmerkkien kautta. Virhehaussa SQL-tekstiin liitetään vain ohjelmassa määriteltyjä ehtoja. Anturin tunnus ja aikarajat välitetään erikseen arvoina.

Taulujen `mittaukset` ja `tilamuutokset` viiteavaimet osoittavat taulun `anturit` pääavaimeen. Viiteavainten tarkistus kytketään päälle jokaisessa yhteydessä. Mittaus-ID käyttää AUTOINCREMENT-määritystä, jotta poistettua tunnusta ei anneta uudelle mittaukselle. Vanhan poistopyynnön uusiminen ei siten vahingossa poista uutta tulosta.

Lohkohaussa alikysely valitsee kullekin anturille uusimman mittauksen tunnuksen. LEFT JOIN säilyttää vastauksessa myös juuri rekisteröidyn anturin, jolla ei vielä ole mittauksia. Silloin `viimeisin_mittaus` on `null`. Indeksi sarakkeille `anturi_id, aika, id` tukee uusimman tuloksen hakua. Sama indeksi palvelee yhden anturin aikavälihakua. Jos aikaleimat ovat samat, tunnus ratkaisee järjestyksen.

## Mittaus, aika ja virhetilanteet

Palvelin lisää vastaanottoajan UTC-ajassa. Valinta yksinkertaistaa laitteen viestiä ja tekee eri anturien ajat vertailukelpoisiksi. Verkkoviiveen takia aika voi poiketa todellisesta mittaushetkestä. Jos laite myöhemmin lähettää vanhoja mittauksia erissä, tarvitaan erillinen laitteen mittausaika.

Tietokannassa ajat ovat samanpituisia ISO 8601 -merkkijonoja mikrosekuntien tarkkuudella. Myös haun rajat muunnetaan UTC-aikaan ennen vertailua. Ilman rajoja anturin tiedoista näytetään kymmenen uusinta mittausta. Aikarajauksella haetaan kaikki väliin kuuluvat mittaukset rajat mukaan lukien. Laajassa tuotantokäytössä pitkät aikavälit kannattaisi sivuttaa.

Lämpötila tallennetaan lukuna. Palvelin hylkää esimerkiksi arvon 21,45 °C, koska pyöristäminen peittäisi virheen lähettävässä laitteessa. Alin sallittu kymmenesosa on −273,1 °C. Puuttuva anturi aiheuttaa vastauksen 404 ja virhetilaan lähetetty muuten kelvollinen mittaus vastauksen 409. Jälkimmäisessä tapauksessa ongelma on resurssin nykytilassa. Virheellinen mittaus itsessään aiheuttaa vastauksen 422.

Nykytila tallennetaan anturille, jotta anturilista voidaan suodattaa suoraan. Tilan päivitys ja historiarivin lisäys kuuluvat samaan transaktioon. SQLite varaa kirjoitusvuoron komennolla `BEGIN IMMEDIATE` jo ennen nykytilan tarkistamista. Jos toinen ilmoitus saapuu samalla hetkellä, se lukee ensimmäisen tallentaman tilan oman vuoronsa alussa. Tämä estää saman siirtymän kirjaamisen kahdesti. Myös mittauksen hyväksyntä ja tallennus tehdään yhden kirjoitusvuoron aikana. Ratkaisu sopii harjoitustyöhön, mutta SQLite käsittelee kirjoittajat vuorotellen, mikä rajoittaa samanaikaista kuormaa.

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

### Miksi samaa arvoa käsitellään eri tavoin?

Jos laite lähettää 21,4 °C kahdesti, kyse voi olla kahdesta aidosta mittauksesta. Palvelin tallentaa molemmat. Jos laite ilmoittaa virheestä kahdesti käymättä välillä normaalitilassa, kyse on edelleen yhdestä vikatilanteesta. Siksi vain tilanvaihdossa on aikainen paluu saman arvon kohdalla. Mikäli verkon uusintalähetys pitäisi erottaa aidosta toisesta mittauksesta, laitteen tulisi lähettää jokaiselle mittaukselle pysyvä viestitunnus.

## Mitä toteutuksesta oppii

Nykytilan ja tapahtumahistorian ero näkyy selvästi yhdellä kokeella. Kun anturi ilmoittaa saman vian kahdesti ja hallinta palauttaa sen toimintaan, tilahistoriassa pitää olla kaksi muutosta, graafissa yksi virhe ja nykyhetken virhelistalla nolla anturia. Pelkkä anturin tilakenttä ei vastaa kysymykseen siitä, milloin vika alkoi. Jokaisen saapuneen viestin laskeminen puolestaan liioittelisi vikojen määrää.

Toinen käytännön havainto liittyy tietokannan päivityksiin. Vaikka kumpikin SQL-lause olisi erikseen oikein, historiarivin lisäys voi epäonnistua tilan päivityksen jälkeen. Testissä lisäys keskeytettiin tarkoituksella tietokannan liipaisimella. Vanhan tilan säilyminen osoitti, miksi molemmat lauseet kannattaa suorittaa samassa transaktiossa.

## Tekoälyn käyttö ja työn tarkistus

Työssä käytettiin OpenAI ChatGPT:tä (Codex) määrittelyn jäsentämiseen, resurssien ja polkujen suunnitteluun, Python- ja SQL-koodin tuottamiseen, testien kirjoittamiseen ja ajamiseen sekä käyttöohjeen ja raportin laatimiseen. Tekoäly laati lisäksi suomenkieliset koodikommentit, toteutussuunnitelman, vaihtoehtovertailun ja tämän oppimispohdinnan luonnoksen ja teki paikalliset Git-commitit. Käytön tavoitteena oli yhdistää kurssin FastAPI- ja tietokanta-aiheet toimivaksi kokonaisuudeksi ja löytää vaatimuksista helposti unohtuvat poikkeustilanteet.

Oikeellisuutta tarkistettiin vertaamalla toteutusta tehtävänannon toimintoihin ja ajamalla 15 automaattista testiä Python 3.13.5:llä Linuxissa. Testit käyttävät erillisiä väliaikaisia SQLite-tiedostoja. Esimerkiksi 12 mittauksesta oletushaku palautti 10 uusinta ja riittävän laaja aikahaku kaikki 12. Kahdeksan yhtäaikaista ilmoitusta samasta virheestä tuotti yhden tapahtuman. Testit tarkistivat myös aikavyöhykkeet, viimeisimmän mittauksen poistamisen, tietojen säilymisen, virhevastauksia ja OpenAPI-mallien olemassaolon.

Sama tekoäly tuotti sekä toteutuksen että testit, joten molemmissa voi olla sama väärä tulkinta. Riippumattoman tarkistuksen voi tehdä vertaamalla määrittelyä käyttöohjeen esimerkkiketjun vastauksiin ja seuraamalla yhden mittauksen kulkua syötemallista SQL-kyselyyn ja vastaukseen. Testit eivät osoita fyysisten laitteiden yhteensopivuutta tai suorituskykyä tehdashallin todellisella kuormalla.
