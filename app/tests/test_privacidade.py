"""A pergunta pode revelar um problema pessoal: não fica no registro de acessos nem guardada no provedor de IA."""
import logging
import re
from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app import main
from app.search import answer_with_evidence

HTML = (Path(main.__file__).parent / "static" / "index.html").read_text(encoding="utf-8")


def _access_line(path):
    logger = logging.getLogger("uvicorn.access")
    record = logger.makeRecord(logger.name, logging.INFO, "", 0, '%s - "%s %s HTTP/%s" %d',
                               ("127.0.0.1:1", "GET", path, "1.1", 200), None)
    kept = logger.filter(record)
    assert kept
    return (kept if isinstance(kept, logging.LogRecord) else record).getMessage()


def test_access_log_keeps_the_route_and_drops_the_question():
    line = _access_line("/api/search?q=fui+demitida+gr%C3%A1vida&uf=DF")
    assert line == '127.0.0.1:1 - "GET /api/search HTTP/1.1" 200'
    assert '"GET /api/stats HTTP/1.1" 200' in _access_line("/api/stats")


def test_search_accepts_the_question_in_the_body(monkeypatch):
    seen = {}
    monkeypatch.setattr(main, "search", lambda q, **filters: seen.update(q=q, **filters) or [])
    monkeypatch.setattr(main, "article_notices", lambda *a, **k: [])
    client = TestClient(main.app)
    response = client.post("/api/search", json={"question": "fui demitida grávida", "uf": "DF"})
    assert response.status_code == 200
    assert seen == {"q": "fui demitida grávida", "sphere": None, "uf": "DF", "law_type": None, "limit": 8}
    # O endereço antigo continua valendo para quem usa a API, com a mesma resposta.
    assert client.get("/api/search", params={"q": "fui demitida grávida", "uf": "DF"}).json() == response.json()
    assert client.post("/api/search", json={"question": "a"}).status_code == 422


def test_screen_never_puts_the_question_in_the_address():
    assert "/api/search?" not in HTML and "URLSearchParams" not in HTML


def test_provider_is_told_not_to_store(monkeypatch):
    import openai

    sent = []

    class FakeClient:
        def __init__(self, **_kwargs):
            self.responses = self

        def create(self, **kwargs):
            sent.append(kwargs)
            return SimpleNamespace(output_text="Resposta [1].", output=[])

    monkeypatch.setattr(openai, "OpenAI", FakeClient)
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("LEGAL_WEB_SEARCH_ENABLED", "true")
    source = {"title": "Lei", "article": "Art. 1º", "text": "Art. 1º Texto."}
    for mode in ("acervo", "auto", "web"):
        answer_with_evidence("Pergunta de teste?", [source], research_mode=mode)
    assert [call["store"] for call in sent] == [False, False, False]


def test_blank_filter_means_no_filter():
    from app.search import _filter_params

    assert _filter_params("", "", "") == (None,) * 6
    assert _filter_params("federal", "", None) == ("federal", "federal", None, None, None, None)


def test_screen_warns_before_sending_to_the_provider():
    notice = re.search(r'<p id="ai-privacy"[^>]*\bhidden>(.*?)</p>', HTML)[1]
    assert "OpenAI" in notice and "nomes" in notice
    assert HTML.index('id="ai-privacy"') < HTML.index('id="submit-btn"')
    assert '$("ai-privacy").hidden = isSearch || !providerEnabled' in HTML
