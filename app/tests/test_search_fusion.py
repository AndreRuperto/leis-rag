from app import ingest
from app.search import fuse


def rows(*ids):
    return [{"id": i} for i in ids]


def order(ranked):
    return [item["data"]["id"] for item in ranked]


def test_without_vectors_keeps_lexical_ranking_and_score():
    ranked = fuse(rows(3, 1, 2), [])
    assert order(ranked) == [3, 1, 2]
    assert ranked[0]["rrf"] == 1 / 61


def test_vectors_outweigh_words_and_agreement_wins():
    assert order(fuse(rows(1, 2), rows(3, 2))) == [2, 3, 1]


def test_default_model_uses_e5_prefixes(monkeypatch):
    class Model:
        def encode(self, texts, **_):
            return texts

    monkeypatch.delenv("EMBEDDING_MODEL", raising=False)
    assert ingest.encode_texts(Model(), ["férias"], "query") == ["query: férias"]
    monkeypatch.setenv("EMBEDDING_MODEL", "sentence-transformers/outro")
    assert ingest.encode_texts(Model(), ["férias"], "query") == ["férias"]
