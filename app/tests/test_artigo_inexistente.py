"""Artigo pedido pelo número que a busca não consegue mostrar: a tela avisa antes dos trechos parecidos."""
import os

import pytest
from fastapi.testclient import TestClient

from app import main, search as search_module
from app.db import connection, init_db
from app.ingest import index_file
from app.referencia import CC, CLT, asked_articles, references
from app.search import article_notices, embedded_text


def test_only_what_the_person_typed_counts_as_asked():
    # A licença-paternidade aponta para o art. 473 da CLT por conta do site: não dá para avisar sobre número não pedido.
    assert references("licença-paternidade") == [(CLT, "473", True)]
    assert asked_articles("licença-paternidade") == []
    assert asked_articles("artigo 9999 do código penal")[0][1] == "9999"
    # Antes, "99999" era lido como 9999, e "12345" como 1234, que existe no Código Civil.
    assert asked_articles("art. 12345 do código civil") == [(CC, "12345", False)]


def test_question_without_article_number_does_not_open_the_database(monkeypatch):
    monkeypatch.setattr(search_module, "connection", lambda: pytest.fail("não deveria abrir o banco"))
    assert article_notices("comprei pela internet e me arrependi") == []


@pytest.mark.parametrize("number, content, expected", [
    ("23", "Art. 21. Texto.\n\nArts. 22 a 24. *(Revogados pelo Decreto-Lei nº 926, de 10/10/1969)*\n\n## Seção",
     "Arts. 22 a 24. (Revogados pelo Decreto-Lei nº 926, de 10/10/1969)"),
    ("1623", "Arts. 1.620 a 1.629. *(Revogados)*", "Arts. 1.620 a 1.629. (Revogados)"),
    ("1636", "**Art. 1.635.** Extingue-se.\n\nArt 1.636. O pai ou a mãe que contrai novas núpcias.",
     "Art 1.636. O pai ou a mãe que contrai novas núpcias."),
    ("197", "**Art. 196.** (Revogado)\n\nArt. l97. Constranger alguém:\n\nI - a exercer ofício.",
     "Art. l97. Constranger alguém: I - a exercer ofício."),
    ("25", "Arts. 22 a 24. *(Revogados)*", None),
    ("9999", "Art 1.636. O pai ou a mãe.", None),
    ("23-A", "Arts. 22 a 24. *(Revogados)*", None),
    # Citação no meio da frase não é o artigo.
    ("186", "Aquele que, por ato ilícito (arts. 186 e 187), causar dano.", None),
])
def test_article_without_its_own_passage(number, content, expected):
    assert embedded_text(number, [content]) == expected


def test_api_sends_the_notices(monkeypatch):
    monkeypatch.setattr(main, "search", lambda *a, **k: [])
    monkeypatch.setattr(main, "article_notices", lambda *a, **k: ["Não encontrei o art. 9.999 (Código Penal)."])
    monkeypatch.setattr(main, "ai_configured", lambda: False)
    client = TestClient(main.app)
    found = client.get("/api/search", params={"q": "artigo 9999 do código penal"}).json()
    assert found["article_notices"] == ["Não encontrei o art. 9.999 (Código Penal)."]
    body = {"question": "artigo 9999 do código penal", "research_mode": "acervo"}
    assert client.post("/api/ask", json=body).json()["article_notices"] == found["article_notices"]
    # A pesquisa só na internet não usa o acervo, então o aviso não se aplica.
    assert client.post("/api/ask", json=body | {"research_mode": "web"}).json()["article_notices"] == []


@pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL"), reason="Requer PostgreSQL com pgvector")
def test_notices_postgresql(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", os.environ["TEST_DATABASE_URL"])
    monkeypatch.setenv("EMBEDDINGS_ENABLED", "0")
    source = tmp_path / CC
    source.parent.mkdir(parents=True)
    source.write_text(
        '---\ntitulo: "Lei nº 10.406 de 10/01/2002"\ntipo: "Lei Ordinária"\nnumero: "10406"\n---\n'
        "# Lei nº 10.406 de 10/01/2002\n\n**Art. 186.** Comete ato ilícito.\n\n"
        "**Art. 1.619.** A adoção de maiores.\n\nArts. 1.620 a 1.629. *(Revogados pela Lei nº 12.010)*\n",
        encoding="utf-8")
    try:
        with connection() as conn:
            init_db(conn)
            index_file(conn, source, tmp_path / "dados")
        assert article_notices("art. 186 do código civil") == []
        missing, = article_notices("art. 9999 do código civil")
        assert missing.startswith("Não encontrei o art. 9.999 (Código Civil)")
        revoked, = article_notices("art. 1.625 do código civil")
        assert "Revogados pela Lei nº 12.010" in revoked and "Não encontrei" not in revoked
        # A tela manda os filtros em branco como "": é o mesmo que não filtrar, na busca e na consulta com IA.
        blank = {"sphere": "", "uf": "", "law_type": ""}
        assert article_notices("art. 186 do código civil", **blank) == []
        assert search_module.search("art. 186 do código civil", **blank)[0]["article"] == "Art. 186"
        hidden, = article_notices("art. 186 do código civil", law_type="Decreto-Lei")
        assert "filtros" in hidden
        absent, = article_notices("art. 5 da lei 15.040")
        assert "não está neste acervo" in absent
        # Só o artigo que falta vira aviso.
        assert len(article_notices("art. 186 e art. 9999 do código civil")) == 1
    finally:
        with connection() as conn:
            conn.execute("DELETE FROM laws WHERE path = %s", (CC,))
