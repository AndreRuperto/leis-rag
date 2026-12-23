"""Se o modelo de vetores falhar, a busca continua por palavras, e a falha aparece no log e em /api/stats."""
import pytest

from app import search


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    monkeypatch.setenv("EMBEDDINGS_ENABLED", "1")
    search.embedding_model.cache_clear()
    monkeypatch.setattr(search, "_semantic_error", False)
    yield
    search.embedding_model.cache_clear()


def test_model_that_does_not_load_is_tried_once(monkeypatch, caplog):
    calls = []

    def broken():
        calls.append(1)
        raise OSError("modelo ausente")

    monkeypatch.setattr(search, "encoder", broken)
    assert search.semantic_status() == "not_loaded"
    assert search.question_vector("férias") is None
    assert search.question_vector("férias") is None
    assert len(calls) == 1
    assert search.semantic_status() == "failed"
    assert "modelo ausente" in caplog.text


def test_encoding_failure_falls_back_and_recovers(monkeypatch):
    class Model:
        broken = True

        def encode(self, texts, **_):
            if self.broken:
                raise RuntimeError("falhou")
            return [[0.5, 0.25]]

    model = Model()
    monkeypatch.setattr(search, "encoder", lambda: model)
    assert search.question_vector("férias") is None
    assert search.semantic_status() == "failed"
    model.broken = False
    assert search.question_vector("férias") == "[0.50000000,0.25000000]"
    assert search.semantic_status() == "ready"


def test_disabled_vectors_are_not_a_failure(monkeypatch):
    monkeypatch.setenv("EMBEDDINGS_ENABLED", "0")
    assert search.question_vector("férias") is None
    assert search.semantic_status() == "off"
