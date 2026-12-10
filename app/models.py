"""Pydantic-skeemat: syöte, tulos ja niiden rajat.

Kaikki palvelimelle tuleva data validoidaan näitä vasten. Rajat ovat tarkoituksella
väljiä mutta realistisia: harrastajan lyönti kentällä, ei laukaisulaskenta.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Lie = Literal["tee", "fairway", "rough", "bunker"]
Strategy = Literal["direct", "layup"]
Risk = Literal["low", "medium", "high"]
ShotResult = Literal["short", "good", "long"]

LIE_LABELS: dict[str, str] = {
    "tee": "Tii",
    "fairway": "Väylä",
    "rough": "Karheikko",
    "bunker": "Bunkkeri",
}

# Syötteen rajat yhdessä paikassa (käytetään myös virheilmoituksissa ja frontendissä).
LIMITS = {
    "distance_m": (10, 350),
    "wind_speed_ms": (0, 25),
    "wind_clock": (1, 12),
    "elevation_m": (-60, 60),
    "hazard_m": (20, 340),
    "layup_pref_m": (30, 200),
    "carry_m": (20, 330),
    # Pelimatkan yläraja syötteen rajoista: 350 m, 25 m/s vastatuuli (+175), ylämäki 60,
    # bunkkeri (/0,85) → 688 m. Pyöristetty ylös 700:aan. Alaraja 0 (moottori rajaa).
    "plays_like_m": (0, 700),
}


class Hazard(BaseModel):
    """Lyöntilinjalla oleva este (vesi, oja, bunkkeri) metreinä lyöntipaikasta."""

    model_config = ConfigDict(extra="forbid")

    front_m: float = Field(ge=LIMITS["hazard_m"][0], le=LIMITS["hazard_m"][1])
    back_m: float = Field(ge=LIMITS["hazard_m"][0], le=LIMITS["hazard_m"][1])
    name: str | None = Field(default=None, max_length=30)

    @model_validator(mode="after")
    def _back_after_front(self) -> "Hazard":
        if self.back_m <= self.front_m:
            raise ValueError("Esteen takareunan täytyy olla kauempana kuin etureunan.")
        return self


class ShotInput(BaseModel):
    """Yhden lyönnin lähtötiedot.

    wind_clock kertoo, MISTÄ tuuli puhaltaa kellotauluna lyöntilinjaan nähden:
    12 = suoraan kohteesta (vastatuuli), 3 = oikealta, 6 = takaa (myötätuuli), 9 = vasemmalta.
    elevation_m: positiivinen = kohde on ylempänä (ylämäki), negatiivinen = alamäki.
    """

    model_config = ConfigDict(extra="forbid")

    distance_m: float = Field(ge=LIMITS["distance_m"][0], le=LIMITS["distance_m"][1])
    wind_speed_ms: float = Field(default=0, ge=LIMITS["wind_speed_ms"][0], le=LIMITS["wind_speed_ms"][1])
    wind_clock: int = Field(default=12, ge=LIMITS["wind_clock"][0], le=LIMITS["wind_clock"][1])
    elevation_m: float = Field(default=0, ge=LIMITS["elevation_m"][0], le=LIMITS["elevation_m"][1])
    lie: Lie = "fairway"
    hazard: Hazard | None = None
    layup_pref_m: float | None = Field(default=None, ge=LIMITS["layup_pref_m"][0], le=LIMITS["layup_pref_m"][1])

    @model_validator(mode="after")
    def _hazard_before_target(self) -> "ShotInput":
        if abs(self.elevation_m) > self.distance_m:
            raise ValueError("Korkeusero ei voi olla suurempi kuin matka.")
        if self.hazard is not None and self.hazard.back_m >= self.distance_m:
            raise ValueError("Esteen täytyy olla ennen kohdetta (takareuna alle kohteen matkan).")
        return self


class Club(BaseModel):
    id: str
    label: str
    carry_m: int


class Adjustment(BaseModel):
    key: Literal["wind", "elevation", "lie"]
    label: str
    meters: int


class Aim(BaseModel):
    direction: Literal["left", "right", "center"]
    meters: int


class WindComponents(BaseModel):
    head_ms: float  # + vastatuuli, − myötätuuli
    cross_ms: float  # + oikealta, − vasemmalta


class Option(BaseModel):
    """Vaihtoehtoinen lyönti. Kanto on aina esteen rajojen ulkopuolella."""

    kind: Literal["direct", "layup"]
    club: Club
    target_m: int
    plays_like_m: int
    note: str


class Advice(BaseModel):
    strategy: Strategy
    club: Club
    target_m: int  # kohde metreinä (lippu tai layup-piste), ennen säätöjä
    plays_like_m: int  # = target_m + sum(adjustments)
    adjustments: list[Adjustment]
    aim: Aim
    risk: Risk
    short_of_target: bool = False
    partial_swing: bool = False
    hazard_margin_m: int | None = None
    wind: WindComponents
    alternatives: list[Option]
    notes: list[str]


class Explanation(BaseModel):
    text: str
    source: Literal["llm", "rules"]


class AdviceResponse(BaseModel):
    input: ShotInput
    advice: Advice
    explanation: Explanation


class ParseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=2, max_length=300)


class ParseResponse(BaseModel):
    input: ShotInput
    source: Literal["llm", "rules"]
    recognized: list[str]  # kentät, jotka löytyivät tekstistä (muut ovat oletuksia)
    # Kentät, jotka golfarin pitää tarkistaa: mainittiin ilman lukua (esim. "alamäkeen"),
    # joten arvo on 0 tai tyhjä. Arvo on lyhyt nimi näytettäväksi, esim. {"elevation_m": "alamäki"}.
    check: dict[str, str] = {}


class ShotFeedback(BaseModel):
    model_config = ConfigDict(extra="forbid")
    club_id: str = Field(min_length=1, max_length=20)
    result: ShotResult
    plays_like_m: int | None = Field(default=None, ge=LIMITS["plays_like_m"][0], le=LIMITS["plays_like_m"][1])


class CarryUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    carry_m: int = Field(ge=LIMITS["carry_m"][0], le=LIMITS["carry_m"][1])


class ClubStats(BaseModel):
    id: str
    label: str
    carry_m: int
    shots: int  # lyönnit viimeisimmän kalibroinnin jälkeen
    short: int
    good: int
    long: int


class Suggestion(BaseModel):
    club_id: str
    label: str
    current_m: int
    suggested_m: int
    shots: int
    short: int
    good: int
    long: int
    reason: str
