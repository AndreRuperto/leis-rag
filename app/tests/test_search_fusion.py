import sys

import pytest

from app import ingest
from app.onnx_encoder import token_ids
from app.search import _context, fuse, pin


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


def test_requested_article_comes_first_without_repeating():
    ranked = fuse(rows(1, 2, 3), [])
    assert order(pin(rows(2), ranked)) == [2, 1, 3]
    assert pin([], ranked) == ranked


def test_ai_context_carries_the_validity_notice():
    text = _context([{"title": "Lei", "article": "Art. 757", "text": "Pelo contrato",
                      "notices": [{"text": "Artigo revogado.", "source_url": "https://exemplo"}]}, {"text": "x"}])
    assert "Aviso de vigência: Artigo revogado.\nFonte cadastrada" in text
    assert text.count("Aviso de vigência") == 1


def test_default_model_uses_e5_prefixes(monkeypatch):
    class Model:
        def encode(self, texts, **_):
            return texts

    monkeypatch.delenv("EMBEDDING_MODEL", raising=False)
    assert ingest.encode_texts(Model(), ["férias"], "query") == ["query: férias"]
    monkeypatch.setenv("EMBEDDING_MODEL", "sentence-transformers/outro")
    assert ingest.encode_texts(Model(), ["férias"], "query") == ["férias"]


def test_encoder_is_off_by_default(monkeypatch):
    monkeypatch.delenv("EMBEDDINGS_ENABLED", raising=False)
    assert ingest.encoder() is None


def test_default_model_uses_onnx_and_other_models_do_not(monkeypatch):
    monkeypatch.setenv("EMBEDDINGS_ENABLED", "1")
    monkeypatch.setattr("app.onnx_encoder.OnnxE5", lambda: "onnx")
    monkeypatch.delenv("EMBEDDING_MODEL", raising=False)
    assert ingest.encoder() == "onnx"
    monkeypatch.setitem(sys.modules, "sentence_transformers", None)
    monkeypatch.setenv("EMBEDDING_MODEL", "sentence-transformers/outro")
    with pytest.raises(RuntimeError, match="avaliacao/requirements.txt"):
        ingest.encoder()


def test_token_ids_follow_xlmr_and_truncate():
    assert token_ids([5, 0, 9]) == [0, 6, 3, 10, 2]
    assert len(token_ids([7] * 600)) == 512
    assert token_ids([]) == [0, 2]


def test_real_model_gives_unit_vectors_close_in_meaning(monkeypatch):
    """Roda só onde as dependências de vetores estão instaladas."""
    for name in ("onnxruntime", "sentencepiece", "huggingface_hub"):
        pytest.importorskip(name)
    monkeypatch.setenv("EMBEDDINGS_ENABLED", "1")
    monkeypatch.delenv("EMBEDDING_MODEL", raising=False)
    model = ingest.encoder()
    laws = ingest.encode_texts(model, ["O empregado tem direito a férias anuais.",
                                       "Matar alguém: pena de reclusão."], "passage")
    question = ingest.encode_texts(model, ["quantos dias posso descansar do trabalho?"], "query")[0]
    assert laws.shape == (2, 384)
    assert abs(float(question @ question) - 1) < 1e-4
    assert question @ laws[0] > question @ laws[1]


def test_simultaneous_first_searches_load_the_model_once(monkeypatch):
    """Cinco primeiras buscas juntas carregavam cinco modelos e derrubavam o servidor por falta de memória."""
    import threading
    import time
    from app import search as module
    loads = []

    def slow_encoder():
        loads.append(1)
        time.sleep(0.05)
        return object()

    monkeypatch.setenv("EMBEDDINGS_ENABLED", "1")
    monkeypatch.setattr(module, "encoder", slow_encoder)
    monkeypatch.setattr(module, "encode_texts", lambda model, texts, kind: [[0.1]])
    module.embedding_model.cache_clear()
    try:
        together = threading.Barrier(5)
        vectors = []

        def first_search():
            together.wait()
            vectors.append(module.question_vector("teste"))

        threads = [threading.Thread(target=first_search) for _ in range(5)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
    finally:
        module.embedding_model.cache_clear()
    assert len(loads) == 1
    assert vectors == ["[0.10000000]"] * 5
