"""Ajaa jäsentimen eval-taulukon (tests/parser_eval.json) sääntöjä ja oikeaa OpenAI API:a vasten.

Käyttö:  uv run python scripts/eval_parser.py
Kutsuu oikeaa API:a vain, jos .env-tiedostossa on OPENAI_API_KEY. Pytest ei aja tätä.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv  # noqa: E402

from app.llm import get_llm  # noqa: E402
from app.parsing import parse_rules, parse_with_llm  # noqa: E402
from app.models import ShotInput  # noqa: E402

DEFAULTS = {"wind_speed_ms": 0, "wind_clock": 12, "elevation_m": 0, "lie": "fairway", "hazard": None, "layup_pref_m": None}


def fields(shot: ShotInput) -> dict:
    d = shot.model_dump()
    if d["hazard"]:
        d["hazard"] = {"front_m": d["hazard"]["front_m"], "back_m": d["hazard"]["back_m"]}
    return {k: d[k] for k in ["distance_m", *DEFAULTS]}


def main() -> None:
    load_dotenv(ROOT / ".env")
    cases = json.loads((ROOT / "tests" / "parser_eval.json").read_text(encoding="utf-8"))["cases"]
    llm = get_llm()
    def rules(t):
        f, _, check = parse_rules(t)
        return ShotInput(**f), check

    def openai(t):
        shot, _, check = parse_with_llm(t, llm)
        return shot, check

    runners = {"säännöt": rules}
    if llm:
        runners["openai"] = openai
    else:
        print("OPENAI_API_KEY puuttuu: ajetaan vain säännöt.\n")
    for name, run in runners.items():
        ok = 0
        for c in cases:
            exp = {**DEFAULTS, **c["expected"], "check": sorted(c.get("check", []))}
            try:
                shot, check = run(c["text"])
                got = {**fields(shot), "check": sorted(check)}
            except Exception as exc:  # noqa: BLE001
                got = {"virhe": type(exc).__name__}
            hit = got == exp
            ok += hit
            if not hit:
                diff = {k: (got.get(k), exp[k]) for k in exp if got.get(k) != exp[k]}
                print(f"  [{name}] ✗ {c['text']}\n      saatu/odotettu: {diff}")
        print(f"{name}: {ok}/{len(cases)} oikein\n")


if __name__ == "__main__":
    main()
