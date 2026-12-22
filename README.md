[Suomeksi](README.fi.md)

# Caddie

Caddie is a golf club advisor for the phone. You describe the shot in your own words (in Finnish),
and it works out the plays-like distance, picks a club from your own bag, and gives the aim, the
risk and two alternatives. The distance and club maths is deterministic Python; an OpenAI model
only reads the sentence and words the explanation, and the app also runs without it.

![Demo: a shot is described in Finnish, Caddie picks a 4-hybrid, shows why, and after the shot is marked long suggests a new distance for the club](docs/demo.gif)

Recorded in rule-based mode without an API key, on a temporary database pre-filled with four
earlier "long" 4-hybrid shots, so that the fifth one produces a suggestion. The UI is in Finnish:
*Tulkitse* = interpret, *Näytä miksi* = show why, *Lyhyt / Hyvä / Pitkä* = short / good / long,
*Bägi* = bag.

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
- The app shows its interpretation as one line next to the result. Tap it to correct any value.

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
  parser also finds them and disagrees. Check the interpretation line.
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

The result is shown before the explanation is requested, so a slow model call does not delay the club.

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

## Learning bag

After each shot you can mark it short, good or long. Once a club has at least 5 marked shots,
Caddie suggests `current + 5 m × (long − short) / shots` over the last 20, if that changes the
distance by at least 3 m; nothing changes until you accept ([`app/store.py`](app/store.py)).

## Tests and evaluation

```bash
uv run pytest                                  # 268 tests, no real API calls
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
| `app/store.py` | SQLite: bag, shots, suggestions |
| `app/main.py` | FastAPI routes, error messages, CSRF header, rate limit |
| `static/` | Frontend without a build step |
| `tests/` | pytest suite |
| `qa/` | Scenario check, screenshot script, before and after screenshots |

Photos are from Unsplash and the fonts are under the SIL Open Font License; credits are in
[`assets/CREDITS.md`](assets/CREDITS.md).

## Known limitations

- No login and one bag per server: everyone who uses the same server shares the clubs and shots.
  That is why there is no public demo yet.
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
