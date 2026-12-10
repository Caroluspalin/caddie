"""Ohut kääre Claude API:n ympärille. Kutsutaan vain, jos ANTHROPIC_API_KEY on asetettu.

LLM:llä on kaksi tehtävää, eikä kumpikaan ole laskentaa:
  (a) vapaan tekstin jäsentäminen strukturoiduksi syötteeksi (structured output), ja
  (b) valmiin tuloksen selittäminen 2–3 lauseella.
Kumpikin tulos tarkistetaan koodilla ennen käyttöä (ks. parsing.py ja explain.py).
"""

from __future__ import annotations

import os
from typing import Protocol

import anthropic

DEFAULT_MODEL = "claude-haiku-5-5"


class LLM(Protocol):
    def complete_json(self, system: str, user: str, schema: dict) -> str: ...
    def complete_text(self, system: str, user: str) -> str: ...


class LLMError(RuntimeError):
    pass


class AnthropicLLM:
    def __init__(self, api_key: str, model: str = DEFAULT_MODEL, timeout: float = 4.0):
        # Kentällä nopeus ratkaisee: lyhyt aikakatkaisu, ei uudelleenyrityksiä.
        # Epäonnistuessa käytetään sääntöpohjaista polkua.
        self.client = anthropic.Anthropic(api_key=api_key, timeout=timeout, max_retries=0)
        self.model = model

    def _call(self, system: str, user: str, output_config: dict) -> str:
        response = self.client.messages.create(
            model=self.model,
            max_tokens=2048,
            system=system,
            messages=[{"role": "user", "content": user}],
            output_config=output_config,
        )
        if response.stop_reason in ("refusal", "max_tokens"):
            raise LLMError(f"stop_reason={response.stop_reason}")
        text = "".join(b.text for b in response.content if b.type == "text").strip()
        if not text:
            raise LLMError("tyhjä vastaus")
        return text

    def complete_json(self, system: str, user: str, schema: dict) -> str:
        return self._call(system, user, {
            "effort": "low",
            "format": {"type": "json_schema", "schema": schema},
        })

    def complete_text(self, system: str, user: str) -> str:
        return self._call(system, user, {"effort": "low"})


def get_llm() -> AnthropicLLM | None:
    key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not key:
        return None
    return AnthropicLLM(
        api_key=key,
        model=os.environ.get("CADDIE_MODEL", DEFAULT_MODEL),
        timeout=float(os.environ.get("CADDIE_LLM_TIMEOUT", "4")),
    )
