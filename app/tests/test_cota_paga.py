"""API paga: exige o código de acesso e só gasta a cota diária quando a OpenAI é chamada."""
from contextlib import contextmanager
from types import SimpleNamespace

import openai
import pytest
from fastapi.testclient import TestClient

from app import main, usage_guard

CODE = {"X-Leis-Access-Token": "codigo-ficticio"}
SOURCE = {"title": "Lei nº 8.078 de 11/09/1990", "article": "Art. 49", "text": "Art. 49. Prazo de 7 dias.",
          "number": "8078", "date": "1990-09-11", "law_type": "Lei Ordinária"}
ASK = {"question": "posso devolver?", "research_mode": "acervo"}


@pytest.fixture
def paid(monkeypatch):
    """Registra as reservas de cota e as chamadas ao provedor, sem banco e sem rede."""
    log = SimpleNamespace(reserved=0, calls=0, sources=[SOURCE], quota_left=True)

    class Conn:
        def execute(self, sql, params=None):
            assert "ai_daily_usage" in sql
            log.reserved += log.quota_left
            return SimpleNamespace(fetchone=lambda: (log.reserved,) if log.quota_left else None)

    @contextmanager
    def connection():
        yield Conn()

    class Client:
        def __init__(self, **_kwargs):
            self.responses = self

        def create(self, **_kwargs):
            log.calls += 1
            return SimpleNamespace(output_text="Prazo de 7 dias [1].", output=[])

    monkeypatch.setenv("OPENAI_API_KEY", "chave-ficticia")
    monkeypatch.setenv("LEGAL_AI_ACCESS_TOKEN", "codigo-ficticio")
    monkeypatch.setenv("LEGAL_AI_RATE_PER_MIN", "30")
    monkeypatch.delenv("LEGAL_WEB_SEARCH_ENABLED", raising=False)
    usage_guard._BUCKETS.clear()
    usage_guard._WRONG.clear()
    monkeypatch.setattr(usage_guard, "connection", connection)
    monkeypatch.setattr(openai, "OpenAI", Client)
    monkeypatch.setattr(main, "search", lambda *a, **k: log.sources)
    monkeypatch.setattr(main, "article_notices", lambda *a, **k: [])
    return log


@pytest.mark.parametrize("headers", [{}, {"X-Leis-Access-Token": "errado"}])
def test_paid_ai_requires_the_access_code(paid, headers):
    response = TestClient(main.app).post("/api/ask", json=ASK, headers=headers)
    assert response.status_code == 403
    assert (paid.calls, paid.reserved) == (0, 0)


def test_paid_answer_reserves_one_query(paid):
    response = TestClient(main.app).post("/api/ask", json=ASK, headers=CODE)
    assert response.status_code == 200 and response.json()["ai_generated"]
    assert (paid.calls, paid.reserved) == (1, 1)


def test_exhausted_quota_never_reaches_the_provider(paid):
    paid.quota_left = False
    response = TestClient(main.app).post("/api/ask", json=ASK, headers=CODE)
    assert response.status_code == 429
    assert paid.calls == 0


@pytest.mark.parametrize("body, sources", [
    (ASK, []),                                                                          # acervo sem trechos
    ({"question": "O que a Constituição fala sobre aborto?", "research_mode": "auto"}, [SOURCE]),   # guia editorial
    ({"question": "posso devolver?", "research_mode": "web"}, []),                       # web desligada
])
def test_answer_without_ai_does_not_spend_the_quota(paid, body, sources):
    paid.sources = sources
    response = TestClient(main.app).post("/api/ask", json=body, headers=CODE)
    assert response.status_code == 200 and not response.json()["ai_generated"]
    assert (paid.calls, paid.reserved) == (0, 0)
