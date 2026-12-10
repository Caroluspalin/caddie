import json

import pytest
from fastapi.testclient import TestClient

from app.main import create_app


class FakeLLM:
    """Korvaa oikean LLM-asiakkaan (OpenAI) testeissä. Palauttaa ennalta annetut vastaukset."""

    def __init__(self, json_reply=None, text_reply=None, raise_error=False):
        self.json_reply = json_reply
        self.text_reply = text_reply
        self.raise_error = raise_error
        self.calls = []

    def complete_json(self, system, user, schema):
        self.calls.append(("json", user))
        if self.raise_error:
            raise TimeoutError("fake timeout")
        return self.json_reply if isinstance(self.json_reply, str) else json.dumps(self.json_reply)

    def complete_text(self, system, user):
        self.calls.append(("text", user))
        if self.raise_error:
            raise TimeoutError("fake timeout")
        return self.text_reply


@pytest.fixture(autouse=True)
def _no_real_api(monkeypatch):
    # Testit eivät koskaan kutsu oikeaa API:a.
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)


@pytest.fixture
def make_client(tmp_path):
    def _make(llm=None, **kw):
        app = create_app(db_path=str(tmp_path / "test.db"), llm=llm, **kw)
        return TestClient(app, raise_server_exceptions=False, headers={"X-Caddie": "1"})

    return _make


@pytest.fixture
def client(make_client):
    return make_client()
