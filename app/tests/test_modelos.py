"""Modelo aposentado derruba a consulta com IA; quando ela falha, o registro precisa dizer por quê."""
import logging
import re
from pathlib import Path
from types import SimpleNamespace

import httpx
import openai
import pytest
from fastapi.testclient import TestClient

from app import main
from app.search import answer_with_evidence

ROOT = Path(main.__file__).parent.parent
SOURCE = {"title": "Lei", "article": "Art. 1º", "text": "Art. 1º Texto."}


@pytest.fixture
def sent(monkeypatch):
    calls = []

    class FakeClient:
        def __init__(self, **_kwargs):
            self.responses = self

        def create(self, **kwargs):
            calls.append(kwargs)
            return SimpleNamespace(output_text="Resposta [1].", output=[])

    monkeypatch.setattr(openai, "OpenAI", FakeClient)
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("LEGAL_WEB_SEARCH_ENABLED", "true")
    for name in ("OPENAI_MODEL", "OPENAI_WEB_MODEL"):
        monkeypatch.delenv(name, raising=False)
    return calls


def test_both_modes_use_a_live_model_with_room_to_reason(sent):
    for mode in ("acervo", "web"):
        answer_with_evidence("Pergunta de teste?", [SOURCE], research_mode=mode)
    assert [call["model"] for call in sent] == ["gpt-6-luna", "gpt-6-luna"]
    # O raciocínio conta no limite de saída: com pouco espaço, a resposta pode vir vazia.
    assert all(call["reasoning"] == {"effort": "low"} and call["max_output_tokens"] >= 4000 for call in sent)


def test_older_model_from_the_environment_gets_no_reasoning(sent, monkeypatch):
    monkeypatch.setenv("OPENAI_MODEL", "gpt-4.1-mini")
    answer_with_evidence("Pergunta de teste?", [SOURCE], research_mode="acervo")
    assert sent[0]["model"] == "gpt-4.1-mini" and "reasoning" not in sent[0]


def test_example_settings_match_the_code():
    # Desligados pela OpenAI: gpt-5-mini em 11/12/2026, gpt-4.1-mini em 14/01/2027.
    for name in (".env.example", "compose.yaml", "app/search.py"):
        path = ROOT / name
        if path.exists():
            assert not re.search(r"gpt-5-mini|gpt-4\.1-mini", path.read_text(encoding="utf-8")), name


def test_provider_failure_is_logged_without_the_question(monkeypatch, caplog):
    def refuse(*_args, **_kwargs):
        raise openai.NotFoundError(
            "modelo fora do ar; pergunta: fui demitida grávida",
            response=httpx.Response(404, request=httpx.Request("POST", "https://api.openai.com/v1/responses")),
            body={"code": "model_not_found", "message": "fui demitida grávida"},
        )

    monkeypatch.setattr(main, "search", lambda *a, **k: [])
    monkeypatch.setattr(main, "article_notices", lambda *a, **k: [])
    monkeypatch.setattr(main, "ai_configured", lambda: False)
    monkeypatch.setattr(main, "answer_with_evidence", refuse)
    with caplog.at_level(logging.ERROR):
        response = TestClient(main.app).post("/api/ask", json={"question": "fui demitida grávida"})
    assert response.status_code == 502
    assert "NotFoundError" in caplog.text and "404" in caplog.text and "model_not_found" in caplog.text
    assert "demitida" not in caplog.text
