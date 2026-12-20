# AnturiAPI – tehdashallin lämpötilojen seuranta

Backend-ohjelmointi · Satakunnan ammattikorkeakoulu · 20.12.2026

## Tehtävän rajaus

Valitsin lopputyöksi AnturiAPIn. Suunnittelin rajapinnan kuvitteelliseen tehdashalliin, jossa Raspberry Pi -anturit lähettävät lämpötiloja palvelimelle. Lähdin liikkeelle siitä, mitä anturi itse tietää. Se tuntee oman tunnisteensa, mutta sen sijainnin määrittää hallinnan käyttäjä. Siksi anturin lähettämä mittausviesti pysyy samanlaisena, vaikka laite siirretään toiseen lohkoon.

Aluksi jouduin pohtimaan, mitä tehtävänannossa kuvatut verkkosivut edellyttävät. Käytin näkymien kuvauksia tarkistuslistana sille, mitä tietoja rajapinnan pitää palauttaa. Esimerkiksi virhetilanteiden kuvaajaa varten tarvitaan tapahtumien ajankohdat. Sama JSON-aineisto sopisi myöhemmin myös mobiilisovellukselle.

Toteutuksen rajasin yhteen Pythonilla ja FastAPIlla rakennettuun REST-rajapintaan. Asennusohjeet ja esimerkkipyynnöt ovat projektin [readme.md](readme.md)-tiedostossa. Reittien pyyntö- ja vastausmallit voi tarkistaa ja pyyntöjä kokeilla Swaggerissa osoitteessa `/docs`.

## Miksi yksi sovellus ja useita moduuleja?

Aiemmilla ohjelmistokehityksen kursseilla opin arvioimaan, kuinka laajaksi sovellus voi kasvaa. Halusin pitää AnturiAPIn sellaisena, että sen voi käynnistää yhdellä komennolla ja että löydän eri toimintojen koodin myös myöhemmin. Valitsin siksi modulaarisen monoliitin.

KirjaAPI- ja BandAPI-harjoituksissa opin etsimään reitin toteutusta sen resurssin perusteella. Sovelsin samaa jakoa lopputyössä. Kun haluan tarkistaa, miten mittaus vastaanotetaan, löydän sen tiedostosta `routers/mittaukset.py`. Tiedostosta `main.py` näen, miten reitit liitetään sovellukseen.

Jaoin HTTP-pyyntöjen käsittelyn resurssikohtaisiin routereihin. Yhteiset säännöt, kuten anturin tilan muuttaminen, sijoitin palvelukerrokseen. Näin hallinta ja automaattinen valvonta käyttävät samaa sääntöä historian tallentamiseen. Erilliset mikropalvelut olisivat vaatineet usean prosessin ylläpitoa ja niiden välisen viestinnän suunnittelua.

## SQLModel ja SQLite

Tehtävänanto rajasi relaatiotietokannaksi SQLiten. Minun päätettäväkseni jäi, miten käsittelen sitä Pythonissa. Vertailin suoria SQL-kyselyjä sqlite3-kirjastolla ja SQLModelia. Halusin harjoitella tietokannan liittämistä osaksi laajempaa ohjelmistoa. SQLModelissa pystyin kuvaamaan taulut Python-luokkina ja käyttämään samoja käsitteitä sovelluslogiikassa.

KirjaAPI-harjoituksessa tallensin uuden kirjan, suljin sovelluksen ja hain kirjan uudelleen käynnistyksen jälkeen. Silloin minulle konkretisoitui ero ohjelman muistissa olevan olion ja tietokantaan tallennetun tiedon välillä.

SQLModelissa pidin siitä, että tietomallit ja tietokantaoperaatiot pysyivät Python-koodissa helposti hahmotettavina. Vastapainoksi osa suoritettavista SQL-kyselyistä jäi piiloon. Suorassa SQL-kyselyssä näkisin heti, mitä käskyä tietokanta suorittaa. Jouduin myös opettelemaan, missä vaiheessa istunnon muutokset vahvistetaan ja miten ne perutaan virheessä.

## Miksi poistan tyhjän lohkon?

Valitsin neljä taulua. Lohko kuvaa hallin fyysistä aluetta, anturi laitetta, mittaus yhtä lämpötilahavaintoa ja tilamuutos siirtymää toimintatilasta toiseen. Anturin pakollinen vierasavain viittaa lohkoon. Vaihtoehtona olisi ollut tallentaa lohkon tunniste suoraan jokaiselle anturille tekstinä.

Oma lohkotaulu antaa jokaiselle lohkolle yhden tunnisteen, johon kaikki sen anturit viittaavat. Jos lohkoon lisätään myöhemmin esimerkiksi kuvaus, sen voi tallentaa yhteen paikkaan.

Aluksi halusin säilyttää tyhjät lohkot. Ajattelin asiaa tehtaan näkökulmasta, sillä fyysinen alue on olemassa vielä anturin siirron jälkeenkin. Luettuani vaatimuksen uudelleen muutin päätöstäni. Tässä työssä jokaisessa lohkossa on oltava vähintään yksi anturi.

Uusi lohko luodaan ensimmäisen anturin yhteydessä. Kun viimeinen anturi siirretään pois, vanha lohko poistetaan samassa transaktiossa. Vierasavain varmistaa, että anturi viittaa olemassa olevaan lohkoon. Sen lisäksi tarvitaan sovelluslogiikkaa tarkistamaan, jäikö vanhaan lohkoon antureita.

## Siirtokoe anturilla 901

Loin lohkot `TESTI_A` ja `TESTI_B`. Asetin ensimmäisen lohkon ainoan anturin 901 virhetilaan ja siirsin sen pyynnöllä `PUT /anturit/901/lohko` lohkoon `TESTI_B`.

Haku `GET /lohkot/TESTI_A` ilmoitti, ettei lohkoa löytynyt. Haulla `GET /anturit/901` näin uuden lohkon ja tilan `virhe`. Varmistin haulla `GET /lohkot/TESTI_B/anturit`, että laite näkyi kohdelohkossa. Tilahistoriassa säilyi alkuperäinen siirtymä normaalitilasta virhetilaan. Anturilla ei ollut mittauksia, joten niiden säilymistä en tällä kokeella varmistanut.

## Resurssit ja polkujen suunnittelu

Hallinta rekisteröi laitteen pyynnöllä `POST /anturit` ja antaa sille tunnisteen ja lohkon. `GET /anturit` palauttaa tunnisteen, lohkon ja tilan jokaisesta anturista. Lohkon näkymässä `GET /lohkot/{tunniste}/anturit` tarvitaan lisäksi viimeisin mittaus aikaleimoineen. Jos mittauksia ei vielä ole, viimeisen mittauksen arvo on `null`.

Yksittäisen anturin haussa `GET /anturit/32` oletuksena ovat kymmenen uusinta mittausta. Kun annan alku- tai loppurajan, saan aikarajaukseen kuuluvat tulokset ilman kymmenen mittauksen rajoitusta. Tilan perusteella voin suodattaa koko anturilistaa esimerkiksi haulla `GET /anturit?tila=virhe`.

Mittaus kuuluu tietylle anturille, joten sen lisäys on anturin polun alla. Yksittäisellä tuloksella on oma tunniste, joten `DELETE /mittaukset/{mittaus_id}` riittää poistamiseen. Poisto ei kumoa sitä, että laitteeseen saatiin yhteys.

## Miten mittaus etenee tietokantaan?

Kokeilin Swaggerissa pyyntöä `POST /anturit/32/mittaukset`. Polku yksilöi anturin, joten JSON-rungoksi riitti `{"lampotila": 21.4}`. Lämpötilan yksikkö on Celsius-aste ja tarkkuus yksi desimaali.

FastAPI tarkistaa syötteen Pydantic-mallin avulla ja välittää reitille tietokantaistunnon `Depends`-riippuvuuden kautta. Reitin käsittelijä hakee anturin ja tarkistaa sen tilan. Se lisää mittauksen ja päivittää viimeisimmän yhteysajan samassa transaktiossa.

Kutsu `db.flush()` antaa mittaukselle tietokannan luoman tunnisteen jo ennen lopullista vahvistusta. Kokeessani sain vastauksen `201 Created`. Mittauksen tunniste oli 1, anturin tunniste 32, lämpötila 21,4 °C ja palvelimen lisäämä vastaanottoaika `2026-12-20T16:25:24.388571Z`. Lopun Z kertoo UTC-ajasta.

## Miksi PUT eikä PATCH?

Erotin lohkon ja tilan toisistaan, koska laitteen siirtämisen ei pidä muuttaa sen toimintatilaa. `PUT /anturit/32/lohko` korvaa lohkotiedon kokonaan. `PUT /anturit/32/tila` asettaa vastaavasti halutun tilan. Saman tilan lähettäminen uudelleen ei lisää historiaan uutta tapahtumaa. PATCH olisi ollut vaihtoehto, jos olisin halunnut muokata useita valinnaisia anturin kenttiä samassa pyynnössä.

## Toimintatilat ja virheiden käsittely

Normaali ja virhe olisivat riittäneet tehtävän perustoimintoihin. Lisäsin tilat huolto ja pois_kaytosta, jotta suunniteltu käyttökatko voidaan erottaa viasta. Käytin StrEnum-luokkaa määrittelemään sallitut merkkijonot yhdessä paikassa. Tilakone määrää erikseen, mihin tiloihin nykyisestä tilasta saa siirtyä.

Laite voi ilmoittaa yleisestä virheestä reitillä `POST /anturit/32/virheet`. Virhetilassa mittausta ei hyväksytä, eikä uusi mittaus palauta laitetta automaattisesti normaalitilaan. Palautus tehdään hallinnan tilapyynnöllä.

Kokeilin anturilla 32 tilaa `rikki`. Se puuttuu sallittujen arvojen luettelosta, joten sain vastauksen `422`. Kun yritin siirtää huollossa olevan anturin suoraan virhetilaan, sain vastauksen `409`. Tällä kertaa arvo oli kelvollinen, mutta siirtymä nykyisestä tilasta oli kielletty.

## Nykytila ja tilahistoria

Haluan nähdä nopeasti, mitkä anturit ovat juuri nyt virhetilassa. Vian selvittämisessä minua taas kiinnostaa, milloin tilanne alkoi ja mitä sitä ennen tapahtui. Nykytila on anturin tiedoissa ja muutokset omassa taulussaan. Vaihtoehtona olisi päätellä nykytila jokaisessa haussa historian viimeisestä tapahtumasta.

Valintani edellyttää, että nykytila ja historia pysyvät yhtenäisinä. Ne tallennetaan samassa transaktiossa. Jos historian tallennus epäonnistuu, myös nykytilan muutos perutaan. `GET /anturit/32/tilamuutokset` palauttaa laitteen siirtymät. `GET /virheet` kokoaa virheiden alkamishetket kuvaajaa varten.

Kokeilin myös laitteen omaa vikailmoitusta. Ennen ilmoitusta mittaus onnistui. Ilmoituksen jälkeen sama mittausreitti vastasi `409 Conflict`. Historiassa näkyi siirtymä `normaali → virhe`, lähteenä `anturi` ja syynä `yleinen_virhe`. Näin pystyin erottamaan laitteen oman ilmoituksen valvonnan havaitsemasta yhteyskatkosta.

## Miten havaitsen hiljentyneen anturin?

Jos anturin sähkönsyöttö katkeaa, se ei välttämättä pysty ilmoittamaan viasta. Lisäsin tätä varten palvelimelle hiljaisuuden valvonnan.

Oletin, että fyysinen anturi lähettää mittauksen kymmenen sekunnin välein. Palvelin tallentaa vain vastaanottamiaan mittauksia. Valitsin vikakynnykseksi viisi minuuttia eli noin 30 väliin jäänyttä mittausta. Kumpikin aika on oma suunnitteluoletukseni.

Valvonta tarkistaa normaalitilassa olevat laitteet käynnistyksessä ja odottaa kierrosten välissä kymmenen sekuntia. Viisi minuuttia lasketaan viimeisimmästä hyväksytystä mittauksesta tai myöhemmin alkaneesta normaalijaksosta. Uuden anturin kohdalla laskenta alkaa rekisteröinnistä. Historiaan kirjataan katkon havaitsemishetki. Varsinaisen laitevian ajankohtaa tai syytä ei voi päätellä pelkästä hiljaisuudesta.

Valitsin FastAPIn lifespan-toiminnon käynnistämään ja pysäyttämään asyncio-valvontatehtävän palvelimen mukana. Tietokannan tarkistus tehdään työntekijäsäikeessä, jotta tietokannan odottaminen ei pysäytä pyyntöjen käsittelyä. Ratkaisu toimii yhdellä palvelinprosessilla ilman erillistä ajastuspalvelua.

## Valvonnan rajat tehtaassa

Viiden minuutin raja kuvaa sitä, kuinka kauan odotan tietoa anturilta. Se ei kerro, kuinka paljon lämpötila on muuttunut. Nopeasti kuumenevan tuotantolaitteen seurannassa viisi minuuttia voi olla liian pitkä aika. Varaston hitaasti muuttuvan lämpötilan seurannassa sama aika voi olla riittävä. Raja pitäisi arvioida erikseen kullekin prosessille.

Jos palvelin on itse pysähdyksissä, se ei pysty vastaanottamaan mittauksia eikä suorittamaan valvontaa. Käynnistyessään uudelleen palvelin voi havaita, että viimeisestä yhteydenotosta on kulunut liian pitkä aika. Tällöin on kuitenkin vaikea päätellä, johtuiko yhteyskatko anturin viasta vai palvelimen seisokista.

## Käyttöoikeudet ja CORS

Opin työn aikana erottamaan selaimen CORS-rajoitukset käyttäjien tunnistamisesta. Määrittelen sallitut alkuperät ympäristömuuttujalla. Alkuperään kuuluvat protokolla, palvelimen nimi ja portti. Oletuksena en salli vastauksen lukemista toisesta selainalkuperästä. Swagger toimii samasta alkuperästä kuin API.

Käyttäjähallinta rajattiin tehtävänannossa myöhemmäksi. Laitteen virheilmoituksella ja hallinnan tilamuutoksella on eri reitit, mutta palvelin ei tunnista kutsujaa. Kuka tahansa rajapintaan pääsevä voi lähettää hallintapyynnön suoraan. Siksi en käyttäisi tätä versiota sellaisenaan avoimessa tuotantoverkossa.

Ensimmäisenä tuotantoparannuksena toteuttaisin käyttäjähallinnan ja laitteiden tunnistamisen. Anturi voisi tunnistautua esimerkiksi laitekohtaisella varmenteella ja lähettää vain omia mittauksiaan ja vikailmoituksiaan. Ylläpitäjä kirjautuisi henkilökohtaisella tunnuksella. Rajaisin laitteen palauttamisen normaalitilaan valtuutetuille ylläpitäjille ja kirjaisin muutoksen tekijän tapahtumalokiin.

## Puutteellisen mittaustiedon kustannus

Jos viallinen anturi palautetaan käyttöön liian aikaisin, tuotanto voi jatkua puutteellisen tiedon varassa. Seurauksena voisi olla virheellisiä tuotteita ja ylimääräinen tuotantokatkos. Jos seisokki maksaisi 1 000 euroa tunnissa, kolmen tunnin katkos maksaisi 3 000 euroa. Kyse on kuvitteellisesta laskuesimerkistä.

IIoT-opinnoissa olen pohtinut, mitä puuttuva tieto voi maksaa tuotantohäiriön aikana. Tilahistoriasta voisi selvittää esimerkiksi, alkoivatko usean anturin katkot samanaikaisesti. Silloin tarkistaisin myös yhteisen verkkoyhteyden tai virransyötön.

Kymmenen sekunnin mittausvälillä yhdeltä anturilta kertyisi 8 640 mittausta vuorokaudessa. Sadalla anturilla määrä olisi 864 000. Selvittäisin tehtaalta, kuinka pitkään alkuperäisiä mittauksia tarvitaan, millä viiveellä niitä saa hakea ja mitä säilytysvelvoitteita toimintaan sovelletaan. Jakaisin aineiston tarpeen mukaan aktiiviseen käyttöön, harvemmin haettavaan lämpimään tallennukseen ja pitkäaikaiseen kylmäarkistoon.

Arvioisin lisäksi anturiverkon eriyttämistä, palomuurisääntöjä ja lokien keskitettyä seurantaa SIEM-järjestelmällä. Nämä ovat jatkokehitysideoita.

## Testaus Windowsissa ja Linuxissa

Kokeilin asennusohjeita eri Windows-koneilla ja Linuxissa. Ajoin automaattiset testit komennolla `python -m unittest -v`. Windowsissa käytin Windows 11 Homea (koontiversio 26300). Viimeisessä ajossa käytössä oli Python 3.12.10. Kurssin arviointiversion toimivuus tarkistettiin erikseen Linuxissa Pythonilla 3.13.5.

| Testattu versio | Läpäisty | Havainto |
| --- | --- | --- |
| Windows · 31fccc3 | 27/27 | Vanha testikokoelma, 1,580 s |
| Windows · 586d629 | 44/46 | Kaksi migraatiovirhettä, 4,369 s |
| Windows · kehityshaara | 43/46 | Lisäksi ajoitustestin poikkeama, 5,256 s |
| Windows · korjaushaara | 46/46 | Kaikki läpi, 4,485 s |
| Linux · d513b22 | 46/46 | Erillinen tarkistusajo, 9,762 s |

Huomasin, että eri projektikansioissa oli eri versioita. Vanhan version 27 hyväksyttyä testiä eivät vielä kattaneet uudempaa koodia. Vaihdoin haaraan `fix/windows-sqlite-migraatio` ja tarkistin sen päivitykset ennen viimeistä Windows-ajoa.

## Kaksi eri ongelmaa ja niiden korjaukset

Kahdessa siirtotestissä SQLite ei saanut avattua vanhan tietokannan varmuuskopiota komennolla `ATTACH DATABASE`. Yhteyden asetuksiin lisättiin `uri=True`, jotta SQLite tulkitsee tiedosto-osoitteen ja sen `mode=ro`-asetuksen oikein. Näin siirto lukee varmuuskopiota kirjoittamatta siihen.

Valvontatestissä mitattu odotus oli noin 15 millisekuntia, vaikka testi vaati vähintään 18 millisekuntia. Testi riippui kellon tarkkuudesta. Korjatussa testissä `AsyncMock` korvaa odotuksen. Testi tarkistaa virheen kirjauksen, asetetun odotusajan ja seuraavan onnistuneen yrityksen oikeassa järjestyksessä. Palvelimen tarkistusväli pysyi ennallaan.

Viimeisessä Windows-ajossa myös molemmat migraatiotestit ja tilapäistä tietokantavirhettä käsittelevä testi onnistuivat. Testien läpäisy kertoo näistä tapauksista. Tehtaan todellista laitekantaa tai kuormaa en testannut.

## Tekoälyn käyttö ja oma työpanokseni

Käytin ChatGPT:tä tehtävänannon tulkintaan, teknologioiden opiskeluun ja ratkaisujen vertailuun. Ohjasin Codexia tuottamaan sovelluskoodin, kommentit, automaattiset testit ja tekniset käyttöohjeet. Valitsin tämän työtavan, koska sain nopeasti vaihtoehtoja vertailtavaksi ja pystyin käyttämään aikaa niiden arviointiin.

Käytin noin viisi tuntia tekoälyn tuottaman koodin ymmärtämiseen. Luin koodin läpi ja pyysin selityksiä kohdista, joiden toimintaa en ymmärtänyt. Kun havaitsin puutteita tai mielestäni liian monimutkaisia ratkaisuja, ehdotin muutoksia. Esimerkiksi tyhjien lohkojen käsittelyä arvioin uudelleen vertaamalla ratkaisua tehtävänantoon.

Päätin muun muassa tietokantamallista, lohkojen elinkaaresta, tilahistoriasta ja valvonnan aikarajoista. Pyysin tiiviit suomenkieliset kommentit, jotta näkisin koodista, mitä kukin osa tekee ja mihin se liittyy. Pidemmät perustelut kokosin raporttiin.

Tarkistin ehdotuksia vertaamalla toimintaa tehtävänantoon ja tekemällä omia kokeita Swaggerissa ja PowerShellissä. Anturin 901 siirtokokeessa tarkistin lopputuloksen erikseen sekä anturin että lohkon näkökulmasta. Windows-testien virheet osoittivat, miksi yhden ympäristön tulos ei vielä riittänyt.

Käytin ChatGPT:tä myös raportin luonnosteluun. Täydensin Word-luonnosta omilla perusteluillani, testihavainnoillani ja oppimiskokemuksillani. ChatGPT yhdisti ne testilokeihin, muokkasi ja oikoluki lopullisen tekstin sekä muotoili raportin Markdown- ja Word-muotoon.

## Mitä opin ja mitä harjoittelen vielä?

Haastavinta oli aluksi tehtävänannon tulkinta ja myöhemmin uusien tekniikoiden yhdistäminen. SQLModelin kautta aloin hahmottaa, miten tietokanta liittyy sovelluksen muuhun rakenteeseen. Lohkoja koskeva päätös opetti minulle, että tuotantoympäristössä järkevältä kuulostavaa ratkaisua pitää verrata juuri tämän työn vaatimuksiin.

Osaan nyt kuvata, miten lämpötilalukema lähetetään rajapintaan ja miten se tallentuu SQLiteen. Swaggerissa pyynnön ja vastauksen vertaaminen auttoi minua erottamaan laitteen lähettämät tiedot niistä, jotka palvelin lisää itse.

Kertaamista tarvitsen vielä siinä, miten koodin eri osat liittyvät toisiinsa. Erityisesti tietokantaistunnon toiminta ja tiedon siirtyminen routerista palvelufunktioihin vaativat lisää harjoittelua.

Seuraavaksi haluan seurata koodissa yhtä epäonnistuvaa tilamuutosta alusta loppuun. Minua kiinnostaa erityisesti kohta, jossa historiakirjauksen virhe peruu samalla anturin nykytilan muutoksen. Sen ymmärtäminen yhdistää minulle tietokannan toiminnan ja sen, mitä rajapinnan käyttäjä näkee.
