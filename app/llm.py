"""Ohut kääre OpenAI API:n ympärille. Kutsutaan vain, jos OPENAI_API_KEY on asetettu.

LLM:llä on kaksi tehtävää, eikä kumpikaan ole laskentaa:
  (a) vapaan tekstin jäsentäminen strukturoiduksi syötteeksi (structured output), ja
  (b) valmiin tuloksen selittäminen 2–3 lauseella.
Kumpikin tulos tarkistetaan koodilla ennen käyttöä (ks. parsing.py ja explain.py).
"""

from __future__ import annotations

import os
from typing import Protocol

from openai import OpenAI

DEFAULT_MODEL = "gpt-5.4-mini"


class LLM(Protocol):
    def complete_json(self, system: str, user: str, schema: dict) -> str: ...
    def complete_text(self, system: str, user: str) -> str: ...


class LLMError(RuntimeError):
    pass


class OpenAILLM:
    def __init__(self, api_key: str, model: str = DEFAULT_MODEL, timeout: float = 6.0):
        # Kentällä nopeus ratkaisee: lyhyt aikakatkaisu, ei uudelleenyrityksiä.
        # Epäonnistuessa käytetään sääntöpohjaista polkua.
        self.client = OpenAI(api_key=api_key, timeout=timeout, max_retries=0)
        self.model = model

    def _call(self, system: str, user: str, text_config: dict | None = None) -> str:
        kwargs: dict = {
            "model": self.model,
            "instructions": system,
            "input": user,
            "max_output_tokens": 1500,
            "reasoning": {"effort": "low"},
            "store": False,
        }
        if text_config:
            kwargs["text"] = text_config
        response = self.client.responses.create(**kwargs)
        if response.status != "completed":
            raise LLMError(f"status={response.status}")
        text = (response.output_text or "").strip()
        if not text:
            raise LLMError("tyhjä vastaus")
        return text

    def complete_json(self, system: str, user: str, schema: dict) -> str:
        return self._call(system, user, {
            "format": {"type": "json_schema", "name": "shot_input", "schema": schema, "strict": True},
        })

    def complete_text(self, system: str, user: str) -> str:
        return self._call(system, user)


def get_llm() -> OpenAILLM | None:
    key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not key:
        return None
    return OpenAILLM(
        api_key=key,
        model=os.environ.get("CADDIE_MODEL", DEFAULT_MODEL),
        timeout=float(os.environ.get("CADDIE_LLM_TIMEOUT", "6")),
    )
