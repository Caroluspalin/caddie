"""Pydanticin virheet selkeiksi suomenkielisiksi viesteiksi."""

from __future__ import annotations

LABELS = {
    "distance_m": "Matka",
    "wind_speed_ms": "Tuulen nopeus",
    "wind_clock": "Tuulen suunta",
    "elevation_m": "Korkeusero",
    "lie": "Lyöntipaikka",
    "hazard": "Este",
    "front_m": "Esteen etureuna",
    "back_m": "Esteen takareuna",
    "layup_pref_m": "Lempimatka",
    "carry_m": "Kantomatka",
    "carries": "Kanto",
    "label": "Nimi",
    "kind": "Tyyppi",
    "club_id": "Maila",
    "result": "Tulos",
    "text": "Teksti",
    "name": "Esteen nimi",
    "plays_like_m": "Pelimatka",
}

# Koko syötettä koskevat virheet (model_validator) kohdistetaan kenttään viestin alun mukaan,
# jotta käyttöliittymä näyttää virheen oikean kentän alla.
ROOT_FIELD = {"Korkeusero": "elevation_m", "Este": "hazard"}


def _fmt(v) -> str:
    return str(int(v)) if isinstance(v, (int, float)) and float(v).is_integer() else str(v)


def translate(errors: list[dict], prefix: tuple = ("body",)) -> list[dict]:
    out = []
    for e in errors:
        loc = [str(p) for p in e.get("loc", ()) if p not in prefix]
        field = ".".join(loc) or "input"
        names = [p for p in loc if not p.isdigit()]  # listan indeksi ei ole kentän nimi
        label = LABELS.get(names[-1], names[-1]) if names else "Syöte"
        typ = e.get("type", "")
        ctx = e.get("ctx") or {}
        if typ == "missing":
            msg = f"{label}: tieto puuttuu."
        elif typ in ("greater_than_equal", "greater_than"):
            msg = f"{label}: arvon täytyy olla vähintään {_fmt(ctx.get('ge', ctx.get('gt')))}."
        elif typ in ("less_than_equal", "less_than"):
            msg = f"{label}: arvo saa olla enintään {_fmt(ctx.get('le', ctx.get('lt')))}."
        elif typ.endswith("_parsing") or typ.endswith("_type"):
            msg = f"{label}: anna luku." if "float" in typ or "int" in typ else f"{label}: virheellinen arvo."
        elif typ == "literal_error":
            msg = f"{label}: sallitut arvot ovat {ctx.get('expected', '')}."
        elif typ == "extra_forbidden":
            msg = f"Tuntematon kenttä: {field}."
        elif typ == "value_error":
            msg = str(e.get("msg", "")).removeprefix("Value error, ")
            if field == "input":
                field = next((f for prefix, f in ROOT_FIELD.items() if msg.startswith(prefix)), field)
        elif typ == "json_invalid":
            msg = "Pyyntö ei ole kelvollista JSONia."
        elif typ == "too_long":
            msg = f"{label}: enintään {ctx.get('max_length')} kerralla."
        elif typ == "too_short":
            msg = f"{label}: anna vähintään yksi luku."
        elif typ == "string_too_long":
            msg = f"{label}: enintään {ctx.get('max_length')} merkkiä."
        elif typ == "string_too_short":
            msg = f"{label}: liian lyhyt."
        else:
            msg = f"{label}: virheellinen arvo."
        out.append({"field": field, "message": msg})
    return out
