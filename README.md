[Suomeksi](README.fi.md)

# Caddie

Caddie is a golf club advisor for the phone. You describe the shot in your own words (in Finnish),
and it works out the plays-like distance, picks a club from your own bag, and gives the aim, the
risk and two alternatives. The distance and club maths is deterministic Python; an OpenAI model
only reads the sentence and words the explanation, and the app also runs without it.

![Demo: a shot is described in Finnish, Caddie picks a club and shows why, and measured carries update the club in the bag](docs/demo.gif)

Recorded in rule-based mode without an API key. The UI is in Finnish: *Kerro lyönti* = describe the
shot, *Pelaa* = plays like, *Miksi?* = why, *Merkkaa lyönti* = log the shot, *Bägi* = bag.

Quick start (needs [uv](https://docs.astral.sh/uv/), no API key), then open http://127.0.0.1:8000:

```bash
uv sync
uv run uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000
```

## What the model does and does not do

The model never picks a club and never calculates a distance. The club, plays-like distance, aim,
risk and alternatives come from [`app/engine.py`](app/engine.py), which is plain rules of thumb
(headwind +2 % per m/s, tailwind −1 % per m/s, rough carries 90 %, bunker 85 %, and so on).

The model (`gpt-5.4-mini` by default) has two jobs:

**1. Turn a sentence into input fields** ([`app/parsing.py`](app/parsing.py))

- The request uses structured output with a strict JSON schema ([`app/llm.py`](app/llm.py)).
- The reply is validated with Pydantic: unknown fields are rejected, and the values must be within
  the limits in [`app/models.py`](app/models.py).
- The model may not invent measurements. Distances, wind speed, elevation and hazard edges have to
  appear in your sentence, as digits or as a Finnish number word.
- If the call fails, the JSON is invalid, a value is out of range, or the distance is missing or
  not in the sentence, the rule-based parser reads the sentence instead. Other unsupported numbers
  are dropped: a wind speed is then taken from a strength word if there is one, and otherwise the
  field is flagged for you to check.
- The interpretation fills the distance and the four tiles under the result. Tap one to correct it.

**2. Explain the finished result in 2–3 sentences** ([`app/explain.py`](app/explain.py))

- The model gets the computed facts, not the task of computing them.
- Code checks the text before it is shown. It rejects numbers and clubs that are not in the result,
  golf slang for clubs, the wrong aim side, "layup" when the advice is not a layup (or the other way
  round), some English words, and the wrong length or sentence count.
- If the check or the call fails, a rule-based text is shown instead. There is no retry.

So a model mistake cannot change how the club is calculated. It can still affect two things:

- **A misread sentence gives the engine wrong input.** The number check does not know whether a
  number went into the right field. The wind strength word ("strong", "light") and the wind
  direction and lie are the model's reading; direction and lie are flagged only when the rule
  parser also finds them and disagrees. Check the tiles.
- **The explanation check is not a proof.** It works on allowed numbers and club names, so a
  sentence that uses an allowed one in the wrong role, for example naming an alternative club as
  the pick, would pass. The club shown in large type always comes from the engine.

## One request

```mermaid
flowchart TD
    A[Sentence in Finnish] --> B{API key set?}
    B -- yes --> C[Model: structured output]
    C --> D{Schema, limits and<br>numbers OK?}
    B -- no --> E[Rule-based parser]
    D -- no --> E
    D -- yes --> F[Shot input, editable in the UI]
    E --> F
    F --> G[engine.py: club, distance,<br>aim, risk, alternatives]
    G --> H[Result on screen]
    H --> I{API key set?}
    I -- no --> M[Show the rule-based text]
    I -- yes --> J[Model writes 2-3 sentences]
    J --> K{is_consistent?}
    K -- yes --> L[Show the model's text]
    K -- no --> M
```

The explanation is requested only when you open *Miksi?*, so a slow model call never delays the club.

## Worked example

Input, with the default bag:

> 150 metriä, kova vastatuuli vähän oikealta, 4 m alamäkeen, vesieste 110-130

(150 m, strong headwind slightly from the right, 4 m downhill, water from 110 to 130 m.)

"Strong" becomes 8 m/s in code, and "slightly from the right, against" becomes 1 o'clock.

| | |
|---|---|
| Distance | 150 m |
| Headwind | +21 m |
| Downhill | −4 m |
| **Plays like** | **167 m** |
| **Club** | **4-hybrid** (carries 165 m, clears the water by 17 m) |
| Aim | 3 m right |
| Risk | medium (less than 20 m to spare over the water) |
| Alternative 1 | 5-wood (175 m), straight at the target |
| Alternative 2 | 9-iron (115 m), lay up to 100 m, short of the water |

A 165 m club for 167 m is intended: the engine accepts the shortest club that carries at least the
plays-like distance minus 3 m.

## Your own bag

You can add, rename and remove clubs. There is no login: the first change creates a bag for that
browser, identified by a random token in an HttpOnly cookie. Only a hash of the token is stored
([`app/store.py`](app/store.py)). Clearing cookies loses the bag, and it cannot yet be moved to
another device.

A club distance is updated in two ways, and nothing changes until you accept the suggestion:

- **Measured carries** (for example from TrackMan): after 5 new ones Caddie suggests the median of
  the last 20, so one bad strike does not drag the number down.
- **Short / good / long** after a shot: after 5 marked shots it suggests
  `current + 5 m × (long − short) / shots` over the last 20.

A suggestion is shown only if it changes the distance by at least 3 m.

With 5 or more measured carries Caddie also knows the club's spread (standard deviation). For a shot
with a hazard it then estimates how many of your shots would carry into it, assuming a normal
distribution. From 10 % the risk is medium and from 25 % high. The spread does not change the club,
and without measurements no percentage is shown.

## Tests and evaluation

```bash
uv run pytest                                  # 289 tests, no real API calls
uv run python scripts/eval_parser.py           # parser eval table
```

Without an API key the eval script scores **15/15 for the rule-based parser**. This says nothing
about the model. The 15 sentences are in [`tests/parser_eval.json`](tests/parser_eval.json) and are
also part of the test suite, so it is a regression check and not a score on unseen text. With a key
the same script also runs the model and calls the real API.

With the server running, `uv run python qa/scenarios.py http://127.0.0.1:8000` checks six shots
against hand-calculated values (it assumes the default bag). GitHub Actions runs the tests on every
push and pull request ([`ci.yml`](.github/workflows/ci.yml)).

## Run it yourself

Clone, then use the quick start above. Python 3.13 is set in `.python-version`.

```bash
git clone https://github.com/Caroluspalin/caddie
cd caddie
cp .env.example .env        # optional: add OPENAI_API_KEY
```

Without a key everything is rule-based.

To try it on a phone, start with `--host 0.0.0.0` and open `http://<computer-ip>:8000` on the same
Wi-Fi. Do this only on a network you trust, because there is no login.

## Structure

| Path | Contents |
|---|---|
| `app/engine.py` | Calculation and the rules of thumb |
| `app/models.py` | Input and result schemas and limits |
| `app/parsing.py` | Rule-based parser and model parser |
| `app/explain.py` | Explanation and its checker |
| `app/llm.py` | OpenAI wrapper (6 s timeout, no retries) |
| `app/store.py` | SQLite: bags, shots, measured carries, suggestions |
| `app/main.py` | FastAPI routes, error messages, CSRF header, rate limit |
| `static/` | Frontend without a build step |
| `tests/` | pytest suite |
| `qa/` | Scenario check, browser walkthrough with screenshots, and pictures of earlier versions |

The font is under the SIL Open Font License, see [`assets/CREDITS.md`](assets/CREDITS.md).

## Known limitations

- No login: a bag lives in one browser and is lost with its cookies.
- The spread covers carry distance only, not left and right.
- The interface, the parser and the explanations are Finnish only.
- Speech input uses the browser's speech recognition. It needs a browser that has it, and https or
  localhost, so it does not work on a plain LAN address.
- The calculation is rules of thumb, not ball flight physics. Elevation is applied to the target,
  not to a hazard or a lay-up point.
- The gaps in the model checks described [above](#what-the-model-does-and-does-not-do).
- The rate limit on the two model routes (30 requests per minute per IP by default) is kept in
  memory, for one process.

## Background

Built for the course "Tekoäly ja työn murros" (AI and the changing nature of work) at Haaga-Helia,
with an AI coding assistant. The prompts and what went wrong along the way are in
[`PROMPTLOG.md`](PROMPTLOG.md) (in Finnish).
