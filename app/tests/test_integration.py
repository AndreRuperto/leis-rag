"""Teste real de PostgreSQL + indexação + busca + endpoint.

Habilitado somente se TEST_DATABASE_URL estiver definido.
"""
import os

import pytest
from fastapi.testclient import TestClient

from app.db import connection, init_db
from app.ingest import index_file
from app.main import app
from app.search import search

pytestmark = pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"),
    reason="Requer TEST_DATABASE_URL apontando para PostgreSQL com pgvector",
)


def test_ingest_and_query_postgresql(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", os.environ["TEST_DATABASE_URL"])
    monkeypatch.setenv("EMBEDDINGS_ENABLED", "0")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    data_root = tmp_path / "dados"
    source = data_root / "federal" / "leis-ordinarias" / "2026" / "lei-teste.md"
    source.parent.mkdir(parents=True)
    source.write_text(
        '---\ntitulo: "Lei de Exemplo do Teste"\ntipo: "Lei Ordinária"\n'
        'numero: "999001"\nfonte: "https://www.planalto.gov.br/"\n---\n'
        "# Lei de Exemplo do Teste\n\n"
        "Art. 1º O direito informacional é garantido nesta norma de teste.\n"
        "Art. 2º São permitidos documentos públicos.\n",
        encoding="utf-8",
    )

    db_path = "dados/federal/leis-ordinarias/2026/lei-teste.md"
    try:
        with connection() as conn:
            init_db(conn)
            state, count = index_file(conn, source, data_root)
            assert state == "indexed"
            assert count >= 2
            conn.commit()
            same_state, same_count = index_file(conn, source, data_root)
            assert (same_state, same_count) == ("unchanged", 0)

        with TestClient(app) as client:
            health = client.get("/api/health")
            assert health.status_code == 200
            results = client.get("/api/search", params={"q": "direito informacional"})
            assert results.status_code == 200
            sources = results.json()["sources"]
            assert any(item["number"] == "999001" for item in sources)
            assert any("Art. 1º" in item["article"] for item in sources)

            filters = client.get("/api/filter-options")
            assert filters.status_code == 200
            law_types = filters.json()["law_types"]
            assert any(row["value"] == "Lei Ordinária" and row["count"] >= 1
                       for row in law_types)

            answer = client.post("/api/ask", json={"question": "direito informacional"})
            assert answer.status_code == 200
            assert answer.json()["sources"]
            assert "Encontrei" in answer.json()["answer"]
    finally:
        with connection() as conn:
            conn.execute("DELETE FROM laws WHERE path = %s", (db_path,))


def test_article_number_search_postgresql(tmp_path, monkeypatch):
    """O artigo pedido pelo número vem primeiro, e sigla com número não derruba a busca."""
    monkeypatch.setenv("DATABASE_URL", os.environ["TEST_DATABASE_URL"])
    monkeypatch.setenv("EMBEDDINGS_ENABLED", "0")
    # Trecho do Código Civil no próprio teste: o CI baixa só a pasta app, sem dados/.
    code = "dados/federal/leis-ordinarias/2002/lei-10406-2002-01-10.md"
    source = tmp_path / code
    source.parent.mkdir(parents=True)
    source.write_text(
        '---\ntitulo: "Lei nº 10.406 de 10/01/2002"\ntipo: "Lei Ordinária"\nnumero: "10406"\n'
        'data: 2002-01-10\nementa: "Institui o Código Civil."\nbaixado_em: 2026-10-13\n---\n'
        "# Lei nº 10.406 de 10/01/2002\n\n"
        "**Art. 927.** Aquele que, por ato ilícito (arts. 186 e 187), causar dano a outrem, fica obrigado a repará-lo.\n\n"
        "**Art. 186.** Aquele que violar direito e causar dano a outrem comete ato ilícito.\n\n"
        "**Art. 757.** Pelo contrato de seguro, o segurador se obriga a garantir interesse legítimo do segurado.\n",
        encoding="utf-8",
    )
    try:
        with connection() as conn:
            init_db(conn)
            index_file(conn, source, tmp_path / "dados")
        for question in ("artigo 186 do Código Civil", "CC 186"):
            first = search(question)[0]
            assert (first["article"], first["law_name"]) == ("Art. 186", "Código Civil")
        revoked = search("art. 757 do Código Civil")[0]
        assert revoked["article"] == "Art. 757" and revoked["status"].startswith("Revogado")
        assert revoked["notices"][0]["source_url"].startswith("https://www.planalto.gov.br/")
        assert search("art. 186 do Código Civil", law_type="Decreto-Lei") == []
        assert isinstance(search("??"), list)
    finally:
        with connection() as conn:
            conn.execute("DELETE FROM laws WHERE path = %s", (code,))
