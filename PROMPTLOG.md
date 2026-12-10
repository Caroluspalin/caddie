# Kehoteloki: Caddie

Tekoäly ja työn murros, vaihe 1: GenAI-kokeilut ohjelmistokehittäjän roolissa.
Jokaisesta kehotteesta: työkalu, kehote sellaisenaan, mitä tapahtui, mikä meni pieleen ja kriittinen arvio.

## Työkalut

| Työkalu | Mihin |
|---|---|
| Claude Code (Claude Opus 5.5) | Sovelluksen suunnittelu, toteutus, testit, QA |
| Claude Code -subagentti (general-purpose) | Erillinen koodikatselmointi: laatu ja bugit |
| OpenAI gpt-5.4-mini (sovelluksen sisällä) | Vapaan tekstin jäsennys ja caddien selitys |
| Unsplash API | Valokuvat (attribuutio README:ssä ja sovelluksessa) |

## Työtapa

- Tekoäly ei laske mailaa tai matkoja: laskenta on deterministinen ja testattu. LLM vain jäsentää tekstin ja selittää valmiin tuloksen.
- Testit kirjoitetaan ennen toteutusta (hyväksymiskriteerit).
- Jokainen kierros tarkistetaan itse: kuvakaappaukset 390 px ja 1440 px, mitatut ajat, testit.

---

## Aiemmat kehotteet (#1–#n)

_Täydennetään myöhemmin: alkuperäinen rakennuskehote ja sen jälkeiset kierrokset (mm. tekoälytoimittajan vaihto Claudesta OpenAI:hin, Unsplash-kuvat)._

---

## Kierros: bugikorjaukset ja UI:n yksinkertaistus

### Havainnot ennen kehotetta (käsin testaamalla ja mittaamalla)

1. **Väärä maila näkyi ruudulla.** "Tulkitse"-painalluksesta uuteen mailaan kului 7,2 s. Koko ajan näkyi edellinen tulos ("5-rauta, 150 m"), vaikka lomake oli jo päivittynyt. Syy: tulos odotti LLM-selitystä.
2. **Jäsennin keksi lukuja.** "alamäkeen" ilman lukua antoi korkeuseroksi −3 m yhdellä ajolla ja −5 m toisella. Tämä on hallusinaatio, joka rikkoo periaatteen "tekoäly ei keksi lukuja".
3. **QA-skripti valehteli.** Kuvakaappaus otettiin ennen kuin uusi tulos oli valmis, koska odotusehto täyttyi vanhalla tuloksella. Siksi kohta 1 jäi tekoälyltä huomaamatta sen omassa laaduntarkistuksessa.
4. **Liikaa yhtä aikaa.** Lyöntineuvossa näkyi kerralla 12 elementtiä. Desktopilla mailan nimi katkesi kahdelle riville ("5-" / "rauta"), ja kartalla esteen nimilappu peitti asteikon.

### Kehote

```
Teen tähän sovellukseen kaksi kierrosta: ENSIN bugikorjaukset, SITTEN UI:n
yksinkertaistus. Commitoi kumpikin omina paloinaan. Älä pushaa GitHubiin.
Ennen kuin aloitat, ota "ennen"-kuvakaappaukset (390 px ja 1440 px) talteen
qa/before/-kansioon raporttia varten.

=== OSA 1: BUGIT (testit ensin, missä mahdollista) ===

1. Hidas tulos. /api/advice odottaa LLM-selitystä ennen kuin maila näytetään.
   Mitattu: "Tulkitse"-klikkauksesta uuteen mailaan 7,2 s, ja koko ajan ruudulla
   näkyy VANHA tulos (esim. "5-rauta, 150 m"), vaikka lomake on jo päivittynyt.
   Käyttäjä voi lyödä väärällä mailalla.
   → Palauta deterministinen tulos heti. Hae selitys erikseen (esim. /api/explain)
     ja näytä se, kun valmistuu. Kun laskenta on kesken, vanha tulos himmennetään
     tai näytetään lataustila. Tavoite: maila näkyy alle 300 ms laskennan
     käynnistymisestä (jäsennyksen jälkeen).

2. Jäsennin keksii lukuja. "alamäkeen" ilman lukua → LLM antoi −3 m yhdellä ja
   −5 m toisella ajolla. Periaate: tekoäly ei keksi lukuja.
   → Jos lauseessa ei ole lukua, kenttä jää 0:ksi ja merkitään "tarkista".
     Validoi koodilla, että jokainen jäsennetty luku esiintyy alkuperäisessä
     tekstissä (tai on sanallinen luku kuten "kymmenen"). Lisää tapaukset
     eval-taulukkoon (tests/parser_eval.json).

3. QA-skripti valehtelee. qa/screenshots.py rivi 42 odottaa, että tulos alkaa
   sanalla "Suoraan". Vanha tulos täyttää ehdon heti, joten "parsed"-kuva otetaan
   ennen uutta tulosta.
   → Odota, että #r-club oikeasti vaihtuu (tai data-attribuutti pyynnön
     id:stä). Lisää skriptiin ajanmittaus klikkauksesta uuteen tulokseen.

=== OSA 2: UI YKSINKERTAISEKSI ===

Ongelma: lyöntineuvossa on kerralla näkyvissä syöte, tuulikello, kolme stepperiä,
lyöntipaikka, este, tulos, erittely, kartta, selitys, vaihtoehdot, palaute ja
valokuva. Kentällä tarvitaan 10 sekunnissa vain maila.

Tyyli: YARDAGE BOOK (golfarin taskuvihko).
- Paperinvalkoinen pohja, yksi tumma mustevihreä kaikkiin viivoihin ja tekstiin,
  harmaa toissijaiseen tekstiin.
- Keltainen VAIN lippuun ja yhteen pääpainikkeeseen.
- Pois: täytetyt vihreät alueet, riskipallot, keltainen selityspalkki,
  "tekstistä"-merkit, korttien varjot.
- Fontit: nykyinen serif-otsikko ja sans pysyvät. Matkamerkintöihin voi käyttää
  tabular-nums-numeroita.

Rakenne, lyöntineuvo:
1. Syötetila: iso tekstikenttä, mikki ja Tulkitse. Tulkinta näkyy YHTENÄ
   muokattavana rivinä: "170 m · vasta 8 m/s · alamäki · este 140–158".
   Napautus avaa korjauslomakkeen. Tuulikello, stepperit, lyöntipaikka ja este
   ovat piilossa, kunnes käyttäjä haluaa korjata.
2. Vastaus: maila ISONA (ei saa katketa riville, esim. "5-" / "rauta" desktopilla:
   white-space: nowrap + clamp()), pelimatka ja tähtäys yhdellä rivillä.
   Mobiilissa vieritä vastaukseen, kun se valmistuu (ei animaatiota, jos
   prefers-reduced-motion).
3. Väyläpiirros vastauksen alla yardage book -tyyliin: ohut viivapiirros,
   matkat merkitty viivan viereen, este vinoviivoitettuna, tuuli pienenä
   nuolena. Labelit eivät saa mennä asteikon tai lentoradan päälle (nyt esteen
   label peittää "150"-merkinnän).
4. "Näytä miksi" -osion takana: säätöjen erittely, caddien selitys,
   vaihtoehdot.
5. "Miten meni? Lyhyt / Hyvä / Pitkä" pienenä rivinä vastauksen alla.
6. Valokuva vain aloitussivulle, ei lyöntineuvoon eikä bägiin.

Bägi: ryhmittele puut, raudat ja wedget. Näytä oletuksena vain matka.
Stepperit tulevat esiin vasta "Muokkaa"-tilassa. Ehdotetut päivitykset pysyvät
ylimpänä.

Desktop: ei kolmea saraketta. Sama yksinkertainen rakenne keskitettynä
(max-width ~ 640 px), tai syöte vasemmalla ja vastaus oikealla.

Säilytä: kaikki toiminnallisuus, testit, saavutettavuus (48 px kohteet,
AA-kontrasti, näppäimistö, ruudunlukijalabelit), Unsplash-attribuutio.

=== LAADUNTARKISTUS ennen kuin sanot "valmis" ===
1. Aja kaikki testit ja jäsentimen eval (säännöt; LLM-versio vain, jos avain on).
2. Aja korjattu qa/screenshots.py. Ota "jälkeen"-kuvat qa/after/-kansioon,
   390 px ja 1440 px: aloitus, syötetila, vastaus (este + tuuli), "Näytä miksi"
   auki, bägi. KATSO kuvat itse ja korjaa, mitä näet.
3. Raportoi mitattu aika klikkauksesta mailaan ennen ja jälkeen.
4. Listaa, mitä et tarkistanut ja mitkä oletukset minun pitää hyväksyä.
```

### Tulos, osa 1: bugit (commit 8bec35b)

- `/api/advice` palauttaa deterministisen tuloksen heti. LLM-selitys haetaan erikseen uudesta `/api/explain`-reitistä. Vanha tulos himmennetään, kun uusi laskenta on kesken.
- Jäsennin hyväksyy luvun vain, jos se esiintyy tekstissä numerona tai lukusanana. Muuten kenttä on 0 ja merkitään tarkistettavaksi. Eval-taulukkoon tuli 5 uutta tapausta.
- **Tekoäly löysi samalla oman aiemman bugin:** "170 metriä alamäkeen" luki luvun 170 korkeuseroksi.
- QA-skripti odottaa nyt uutta pyyntö-id:tä tekstin sijaan ja mittaa ajan klikkauksesta mailaan.
- Uudet testit: `tests/test_speed.py`, laajennettu `tests/test_parser.py`.
**Mitattu aika** (ajat tiedostoissa `qa/before/timing.json` ja `qa/after/timing.json`):

| | Ennen | Jälkeen |
|---|---|---|
| Klikkauksesta uuteen mailaan | 3,9–5,0 s QA-skriptillä (käsin mitattu 7,2 s) | 1,5–2,3 s |
| Laskennan alusta mailaan | odotti LLM-selitystä | 11–15 ms (tavoite alle 300 ms) |

Jäljelle jäävä 1,5–2 s on kokonaan OpenAI-jäsennystä. Sen ajan vanha tulos näkyy himmennettynä, joten sitä ei voi luulla uudeksi. Ennen-ajoissa vaihteluväli oli suuri: QA-skripti mittasi 3,9–5,0 s, mutta käsin mitattu aika oli 7,2 s, koska LLM-vastausten kesto vaihtelee.

### Tulos, osa 2: UI (commit 5ff05d4)

- Lyöntineuvo on yhdessä palstassa myös desktopilla (max 640 px).
- Tulkinta näkyy yhtenä rivinä, ja puuttuvat luvut on merkitty "tarkista". Napautus avaa korjauslomakkeen.
- Maila näkyy isona yhdellä rivillä 320, 390 ja 1440 px:n leveydellä, eikä sivu vieritä sivuttain.
- Mobiilissa näkymä vierittyy vastaukseen.
- Väyläpiirros on viivapiirros. Asteikko ja nimiöt ovat omissa sarakkeissaan, joten ne eivät enää mene päällekkäin.
- Erittely, selitys ja vaihtoehdot ovat "Näytä miksi" -osion takana.
- Bägi on ryhmitelty (puut, raudat, wedget), ja stepperit näkyvät vain muokkaustilassa. Valokuva on vain aloitussivulla.
- Kuvat: `qa/before/` ja `qa/after/` (390 px ja 1440 px).

**Kuvakaappauksista löytyi virheitä, jotka agentti korjasi itse:** tulkintarivillä näkyi teksti "null", ja "Korjaa"-linkki näkyi tyhjässä tilassa. Tällä kertaa agentin oma visuaalinen tarkistus toimi, koska QA-skripti oli korjattu kuvaamaan oikeaa tilaa.

### Kriittinen arvio

- Tekoälyn oma laaduntarkistus ei ollut luotettava: se raportoi tarkistaneensa kuvakaappaukset, mutta skripti kuvasi väärän tilan. Ihmisen piti mitata ja katsoa itse.
- LLM:n hallusinaatio näkyi juuri siinä, missä ohjeistus kielsi sen (luvut). Kehotteen kielto ei riitä. Tarvitaan koodilla tehtävä validointi, joka hylkää tekstistä puuttuvat luvut.
- Ensimmäinen UI oli teknisesti valmis mutta käyttötilanteeseen väärä: tekoäly näytti kaiken, mitä osasi laskea. Yksinkertaistus vaati ihmisen arvion siitä, mitä golfari tarvitsee 10 sekunnissa.

---

## Kierros: erillinen koodikatselmointi subagentilla

Riippumaton katselmointi Claude Coden subagentilla: uusi agentti ilman toteutuksen kontekstia, vain lukuoikeus, ei LLM-kutsuja. Katselmoinnin kohde oli viimeisin commit.

### Kehote

```
Olet kokenut Python/FastAPI- ja frontend-koodikatselmoija. Katselmoi projekti
/Users/caroluspalin/Documents/repot/caddie (golfin AI-caddie: FastAPI + SQLite +
vanilla JS, OpenAI-jäsennin ja -selitys). Toinen kehittäjä muokkaa samaan aikaan
frontendia, joten katselmoi VIIMEISIN COMMIT -tila, älä keskeneräisiä muutoksia.
ÄLÄ muokkaa mitään tiedostoja, älä committaa, älä kutsu OpenAI-rajapintaa (ei
.env-avainta käyttäviä skriptejä). Saat ajaa testit: uv run pytest -q.

Tarkista:
1. Oikeellisuus: laskentamoottorin nyrkkisäännöt (vastatuuli +2 %/m/s, myötätuuli
   −1 %/m/s, korkeusero 1:1, karheikko −10 %, bunkkeri −15 %, sivutuuli
   0,5 %/m/s, driver vain tiiltä, esteen ylitys 10 m marginaalilla, layup aina
   esteen eteen), reunatapaukset (0-matka, negatiiviset, valtavat arvot, este
   kohteen takana, tyhjä bägi).
2. Tekoälyn rajat: voiko LLM:n jäsennys tai selitys päästää läpi keksittyjä lukuja
   tai mailoja? Validoidaanko LLM:n JSON skeemaa vasten? Toimiiko kaikki ilman
   API-avainta?
3. Tietoturva: syötteiden validointi, innerHTML/XSS, CSRF-otsake, salaisuudet, SQL.
4. Koodin laatu: kuolleet polut, toisto, virheenkäsittely, testikattavuuden aukot.

Vastaa suomeksi tiiviisti: lista löydöksistä vakavuusjärjestyksessä (vakava /
keskitaso / pieni), jokaisessa tiedosto:rivi, mikä on vialla, konkreettinen
esimerkkisyöte joka sen laukaisee (jos bugi) ja korjausehdotus. Merkitse
erikseen, mitkä varmistit ajamalla koodia ja mitkä ovat päätelmiä koodia
lukemalla. Kerro testiajon tulos. Älä keksi löydöksiä: jos jokin osa-alue on
kunnossa, sano se.
```

### Tulos (katselmoitu commit 8bec35b)

**Testit:** 235 passed. Subagentti ajoi kokeensa erillisellä `git archive` -kopiolla ja testasi LLM-polut väärennetyllä LLM-oliolla, joten OpenAI:ta ei kutsuttu. Se merkitsi jokaisen löydöksen joko ajetuksi ([AJETTU]) tai koodia lukemalla päätellyksi ([LUETTU]).

| # | Vakavuus | Löydös | Esimerkki | Varmistettu |
|---|---|---|---|---|
| 1 | Vakava | Selityksen tarkistin (`app/explain.py`, `is_consistent`) tunnistaa vain numerot ja mailat muodossa "7-rauta". Keksityt luvut sanoina, mailaslangi ja väärä suunta menevät läpi. | Neuvo 5-rauta / 150 m. "Pelimatka on sataseitsemänkymmentä metriä. Ota seiskarauta" → hyväksytään. "Ota puttari ja tähtää vasemmalle" → hyväksytään. | Subagentti ajoi, toistettu itse ✔ |
| 2 | Vakava | Pelimatka voi olla negatiivinen tai yli 400 m. Silloin palautteen tallennus (`/api/shots`) antaa 422, eikä käyttäjä voi merkitä lyöntiä. | `distance 10, elevation −60` → pelimatka −50 m, maila LW | Subagentti ajoi, toistettu itse ✔ |
| 3 | Keskitaso | Layup-kohde voi olla pidempi kuin maila kantaa, eikä siitä varoiteta. | 300 m, este 250–270 → "layup 240 m" 3-puulla, joka kantaa 190 m, riski "matala" | Subagentti ajoi, toistettu itse ✔ |
| 4 | Keskitaso | LLM-jäsennyksen luvut tarkistetaan vain sen perusteella, esiintyvätkö ne tekstissä. Etumerkkiä tai kenttää ei tarkisteta, ja sanallinen "kova tuuli" voi muuttua nollaksi. | "ylämäkeen 5 m" + LLM −5 → hyväksytään. "tuuli 4 m/s" + LLM korkeusero 4 → hyväksytään | Subagentti ajoi väärennetyllä LLM:llä |
| 5 | Keskitaso | LLM-reiteillä ei ole kulu- eikä pyyntörajaa. Palvelin kuuntelee osoitteessa 0.0.0.0, joten kuka tahansa samassa verkossa voi kuluttaa API-avainta. | — | Koodia lukemalla |
| 6 | Pieni | Sääntöjäsennin tulkitsee jokaisen välin "a-b" esteeksi. | "tuuli 3-5 m/s" → virhe | Subagentti ajoi |
| 7 | Pieni | Tähtäyksen docstring ("kantomatkasta") ei vastaa koodia (`target_m`). | — | Koodia lukemalla |
| 8 | Pieni | Tyhjä bägi kaatuisi (IndexError). API:n kautta tähän ei nyt pääse. | — | Koodia lukemalla |
| 9 | Pieni | `/api/explain` laskee neuvon uudelleen. Jos bägiä muutetaan kesken, selitys voi koskea eri mailaa. | — | Koodia lukemalla |
| 10 | Pieni | `/api/docs` on auki. | — | Koodia lukemalla |
| 11 | Pieni | Testeistä puuttuvat äärisyötteet, selityksen lukusanat ja slangi, LLM:n kenttäsekaannukset, liian pitkä layup ja väli "3-5 m/s". | — | Koodia lukemalla |

**Kunnossa (subagentin mukaan):**
- Nyrkkisäännöt laskevat oikein, ja säädöt summautuvat pelimatkaan.
- Syötteiden rajat ja `extra="forbid"` toimivat.
- Sovellus toimii täysin ilman API-avainta.
- LLM:n JSON validoidaan (`strict` ja Pydantic).
- CSRF-suoja toimii (403 ilman otsaketta).
- SQL-kyselyt on parametrisoitu.
- `innerHTML`-käyttöä ei ole.
- `.env` ei ole päätynyt yhteenkään committiin.

### Kriittinen arvio

- Katselmointi kannatti. 235 vihreää testiä eivät löytäneet yhtään näistä, koska testit oli kirjoitettu samalla oletuksella kuin koodi. Riippumaton agentti ilman toteutuksen kontekstia keksi syötteitä, joita toteuttava agentti ei ollut ajatellut.
- Tärkein löydös liittyy suoraan tekoälyn turvallisuuteen: hallusinaatiotarkistin oli olemassa ja testattu, mutta se oli liian kapea. "Tarkistettu"-merkintä sovelluksessa lupasi enemmän kuin tarkistin teki.
- Kolme vakavinta löydöstä toistettiin itse ajamalla. Koodia lukemalla tehdyt löydökset (5, 7–10) ovat päätelmiä, ei varmistettuja bugeja.
### Korjauskierros (commitit bd2df89 ja 6a930d4)

Korjauskehote antoi löydökset 1–11 toteuttavalle agentille. Sen tulos:

| Löydös | Korjaus |
|---|---|
| 1 Selityksen tarkistin | Lukusanat muunnetaan numeroiksi ennen lukujen tarkistusta. Mailaslangi hylätään. Selityksessä mainitun suunnan on vastattava tähtäystä ja layupin strategiaa. |
| 2 Pelimatkan rajat | Korkeusero ei saa olla matkaa suurempi. Pelimatka on aina ≥ 0. `plays_like_m`-kentän raja on 0–700, ja virheissä on suomenkieliset nimet. |
| 3 Liian pitkä layup | Layup-kohde lyhennetään mailan kantoon. Samalla tulee huomio ja riski nousee keskitasolle. |
| 4 LLM-jäsennin | Korkeuseron etumerkin on vastattava suuntaa. Nolla hyväksytään vain, jos teksti tukee sitä. Lyöntipaikka ja tuulen suunta tarkistetaan sääntöjäsenninä vastaan. |
| 5 Pyyntöraja | LLM-reiteillä on raja 30 pyyntöä / min / IP (429), ja oletushost on 127.0.0.1. |
| 6–10 Pienet | "3-5 m/s" ei ole este. Tyhjästä bägistä tulee selkeä virhe. `/api/docs` on käytössä vain asetuksella `CADDIE_DOCS=1`. Docstringit on päivitetty. |

Uudet testit ovat tiedostossa `tests/test_review.py` (31 kpl), ja katselmoinnin esimerkit ajetaan uudelleen skriptillä `qa/review_examples.py`. Testit kirjoitettiin ennen korjauksia, ja 28 niistä kaatui ensin. Korjausten jälkeen testejä oli 266 ja kaikki menivät läpi. Jäsentimen eval antoi 15/15 sekä säännöillä että OpenAI:lla, ja skenaarioista 6/6 meni oikein.

**Katselmoinnin esimerkit ennen ja jälkeen** (`qa/review_examples.py`):

| Esimerkki | Ennen | Jälkeen |
|---|---|---|
| Selitykset 1a–1d (lukusanat, slangi, väärä suunta, layup) | kaikki hyväksyttiin | kaikki hylätään |
| 10 m, korkeusero −60 | pelimatka −50 | validointivirhe |
| `/api/shots` pelimatkalla 618 m | 422 | 201 |
| 300 m, este 250–270 | layup 240 m 3-puulla (kantaa 190), riski matala | layup 193 m, riski kohtalainen |
| LLM-jäsennys 4a–4d | ei tarkistusmerkkejä | oikea kenttä merkitty tarkistettavaksi |
| 35 jäsennyspyyntöä samasta IP:stä | 35 × 200 | 30 × 200 ja 5 × 429 |
| README:n oletushost | 0.0.0.0 | 127.0.0.1 |
| "tuuli 3-5 m/s" | virhe (luettiin esteeksi) | ei estettä, tuuli 5 m/s |
| Bägissä vain driver, lyönti väylältä | kaatuminen (IndexError) | selkeä virhe |
| `/api/docs` | 200 | 404 |

**Agentti korjasi oman väitteensä.** Edellisessä raportissaan se väitti, että tekoäly antoi väärän marginaalin (10 m, vaikka oikea olisi 32 m). Myöhemmin se totesi väitteen vääräksi: vastatuuli siirtää esteen takareunan pelimatkaksi 180 metriin, joten marginaali oli oikeasti 10 m. Tekoälyn raportteihinkaan ei siis voi luottaa tarkistamatta.

**Mitä agentti ei tarkistanut** (sen oma lista):
- Pyyntöraja on yhden prosessin muistissa. Se nollautuu uudelleenkäynnistyksessä, eikä se toimi useammalla workerilla eikä välityspalvelimen takana.
- Slangilista ei ole kattava, ja lyhyt sääntö (esim. "kasi") voi osua oikeaan sanaan.
- Selitysten hylkäysastetta oikealla OpenAI:lla ei mitattu. Tiukempi tarkistin voi pudottaa selityksiä sääntöteksteiksi aiempaa useammin.
- Kun tekoälyn ja sääntöjäsentimen tulkinnat eroavat, arvoksi jää tekoälyn tulkinta ja ero merkitään tarkistettavaksi. Avoin päätös: pitäisikö sääntöjäsentimen voittaa?
- Tarkistusmerkkejä ei katsottu selaimessa ristiriitatapauksessa.

**Toinen kierros: automaattinen tietoturvakatselmointi löysi vian korjauksesta.** Pyyntörajan muisti saattoi kasvaa rajatta. Vanhoja pyyntöjä karsittiin vain, kun sama IP palasi, joten kerran käyneiden osoitteiden jonot eivät koskaan tyhjentyneet. Monesta osoitteesta tulevat pyynnöt olisivat voineet täyttää muistin. Korjaus (6a930d4):
- Seurattavia osoitteita on enintään 10 000.
- Vanhentuneet pyynnöt karsitaan kaikilta osoitteilta, ja tarvittaessa pidimpään käyttämättä ollut osoite poistetaan.
- IPv6-osoitteet ryhmitellään /64-verkoittain, joten osoitetta vaihtamalla ei saa lisää kiintiötä.

Testit kirjoitettiin ensin, ja ne kaatuivat ennen korjausta. Rajoitus jää voimaan: pyyntöraja toimii vain yhdessä prosessissa eikä oikein välityspalvelimen takana.

**Varmistettu itse korjausten jälkeen:**
- Kaikki 268 testiä menevät läpi.
- Tarkistin hylkää nyt molemmat esimerkkiselitykset ("sataseitsemänkymmentä metriä… seiskarauta" ja "puttari… vasemmalle").
- Syöte "10 m, korkeusero −60" hylätään.
- Layup-tapauksessa (300 m, este 250–270) kohde on nyt 193 m 3-puulla (kanto 190), ja riski on keskitaso.

**Arvio:**
- Korjaus toi mukanaan uuden vian. Pyyntöraja lisättiin katselmoinnin perusteella, mutta sen ensimmäinen toteutus oli itse haavoittuva. Tämä on hyvä esimerkki siitä, miksi tekoälyn korjauksetkin pitää katselmoida.
- Kaksi eri katselmointia (laatu- ja tietoturvakatselmointi) löysivät eri asioita.
- Agentti merkitsi itse, mitä se jätti tarkistamatta. Ne ovat ihmisen päätettäviä tai testattavia asioita, eivät valmiita ratkaisuja.

---

## Lisättävä myöhemmin

- [ ] Aiemmat kehotteet (#1–#n) ja niiden virheet.
- [ ] Korjauskehote sanasta sanaan katselmointikierrokseen (kopioi lähettämäsi versio).
- [ ] Yhteenveto raporttiin: mitä tekoäly teki hyvin, missä ihminen oli välttämätön.
