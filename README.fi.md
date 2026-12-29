[In English](README.md)

# Caddie

Golfin AI-caddie puhelimeen. Kerro matka, tuuli, korkeusero, lyöntipaikka ja mahdollinen este.
Caddie laskee pelimatkan, valitsee mailan omista matkoistasi, kertoo tähtäyksen ja riskin ja
ehdottaa kahta vaihtoehtoa. Lyönnin jälkeen merkitset sen lyhyeksi, hyväksi tai pitkäksi, ja
viiden lyönnin jälkeen Caddie ehdottaa mailalle uutta matkaa.

## Käynnistys

```bash
uv sync
cp .env.example .env          # valinnainen: lisää OPENAI_API_KEY
uv run uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000
```

Oletuksena palvelin näkyy vain omalle koneelle: http://127.0.0.1:8000. Puhelimella testaamista
varten käynnistä lähiverkkoon (`--host 0.0.0.0`) vain luotetussa wifissä, sillä sovelluksessa
ei ole kirjautumista. Tekoälyä kutsuvilla reiteillä (`/api/parse`, `/api/explain`) on pyyntöraja
30/min/IP (`CADDIE_RATE_LIMIT`). API-dokumentaatio `/api/docs` aukeaa vain, kun `CADDIE_DOCS=1`.

```bash
uv run uvicorn app.main:create_app --factory --host 0.0.0.0 --port 8000
```

Avaa puhelimella `http://<koneen-ip>:8000` samassa wifissä. Selaimen valikosta "Lisää
kotinäytölle" asentaa sovelluksen (PWA). Puheentunnistus vaatii selaimessa HTTPS-yhteyden
tai localhostin, joten lähiverkon IP-osoitteessa mikrofoninappi voi jäädä piiloon.

## Tekoälyn rooli

LLM ei koskaan laske mailaa tai matkoja. Laskenta on deterministinen ja dokumentoitu
nyrkkisääntöinä tiedostossa `app/engine.py`. OpenAI-malli (`gpt-5.4-mini`, vaihdettavissa
`.env`-tiedostossa `CADDIE_MODEL`-muuttujalla) tekee vain kaksi asiaa:

1. **Jäsentää vapaan tekstin** structured outputilla. JSON validoidaan Pydantic-skeemaa vasten,
   ja virheellinen tai rajojen ulkopuolinen vastaus johtaa sääntöpohjaiseen jäsentimeen.
2. **Selittää valmiin tuloksen** 2–3 lauseella. Koodi tarkistaa, ettei tekstissä ole lukuja tai
   mailoja, joita tuloksessa ei ole. Jos on, käytetään sääntöpohjaista tekstiä.

Ilman API-avainta kaikki toimii sääntöpohjaisesti.

## Oma bägi

Mailoja voi lisätä, nimetä uudelleen ja poistaa. Kirjautumista ei ole: ensimmäinen muutos luo
selaimelle oman bägin, joka tunnistetaan evästeestä. Evästeiden tyhjennys hävittää bägin.

- **Mitatut kannot** (esim. TrackMan): viiden uuden mittauksen jälkeen Caddie ehdottaa mediaania.
- **Hajonta** näkyy, kun mittauksia on viisi. Esteen kohdalla siitä lasketaan, kuinka moni lyönti
  jäisi esteeseen, ja se voi nostaa riskiä. Mailan valintaa se ei muuta.

Vanhan version `caddie.db` siirtyy uuteen muotoon käynnistyksessä. Alkuperäisestä jää kopio
`caddie.v1.db`, ja vanhan bägin saa ensimmäinen selain, joka muuttaa bägiä.

## Testit ja laaduntarkistus

```bash
uv run pytest                                # hyväksymiskriteerit, ei oikeita API-kutsuja
uv run python scripts/eval_parser.py         # jäsentimen eval-taulukko (OpenAI, jos avain on)
uv run python qa/scenarios.py URL            # 6 realistista skenaariota käsin laskettuja arvoja vasten
uv run playwright install chromium
uv run python qa/screenshots.py URL          # kuvakaappaukset 390 px ja 1440 px
```

## Rakenne

| Polku | Sisältö |
|---|---|
| `app/engine.py` | Laskentamoottori ja nyrkkisäännöt |
| `app/models.py` | Syötteen ja tuloksen skeemat ja rajat |
| `app/parsing.py` | Sääntöjäsennin ja LLM-jäsennin |
| `app/explain.py` | Selitys ja sen tarkistin |
| `app/store.py` | SQLite: bägit, lyönnit, mitatut kannot, ehdotukset |
| `app/main.py` | FastAPI-reitit, virheviestit, CSRF-suoja |
| `static/` | Frontend ilman build-vaihetta |
| `assets/` | Fontti ja ikonit |
| `tests/parser_eval.json` | Jäsentimen 10 lauseen eval-taulukko |
