"""Teste real de PostgreSQL + indexação + busca + endpoint.

Habilitado somente se TEST_DATABASE_URL estiver definido.
"""
import os

import pytest
from psycopg.rows import dict_row
from fastapi.testclient import TestClient

from app.db import connection, init_db
from app.ingest import index_file
from app.main import app
from app.search import Collection, search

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


def test_collection_separates_adct_postgresql(tmp_path, monkeypatch):
    """O ADCT repete os números da Constituição no mesmo arquivo."""
    monkeypatch.setenv("DATABASE_URL", os.environ["TEST_DATABASE_URL"])
    monkeypatch.setenv("EMBEDDINGS_ENABLED", "0")
    path = "dados/constituicao.md"
    file = tmp_path / path
    file.parent.mkdir(parents=True)
    file.write_text(
        '---\ntitulo: "Constituição de teste"\ntipo: "Constituição"\n---\n# Constituição de teste\n\n'
        "**Art. 1º** A República é formada pela união indissolúvel.\n\n"
        "**Art. 10.** É assegurada a participação dos trabalhadores nos colegiados.\n\n"
        "# ATO DAS DISPOSIÇÕES CONSTITUCIONAIS TRANSITÓRIAS\n\n"
        "**Art. 1º.** O Presidente prestará o compromisso.\n\n"
        "**Art. 10.** Até que seja promulgada a lei complementar, a gestante tem estabilidade.\n",
        encoding="utf-8",
    )
    try:
        with connection() as conn:
            init_db(conn)
            index_file(conn, file, tmp_path / "dados")
        with connection() as conn:
            conn.row_factory = dict_row
            collection = Collection(conn)
            assert collection.has_law(("cf", ""), "1988") and not collection.has_law(("cf", ""), "1967")
            assert "colegiados" in collection.article(("cf", ""), "10")[0]
            text, found = collection.article(("adct", ""), "10")
            assert "gestante" in text and found["law_name"].startswith("ADCT")
            assert collection.article(("adct", ""), "999") is None
        names = {row["text"][:60]: row["law_name"] for row in search("gestante estabilidade participação colegiados")}
        assert {name for text, name in names.items() if "Até que" in text} == {"ADCT (Constituição Federal)"}
        assert {name for text, name in names.items() if "assegurada" in text} == {"Constituição Federal"}
    finally:
        with connection() as conn:
            conn.execute("DELETE FROM laws WHERE path = %s", (path,))


def test_file_without_passages_drops_the_old_text(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", os.environ["TEST_DATABASE_URL"])
    source = tmp_path / "dados" / "federal" / "lei-esvaziada.md"
    source.parent.mkdir(parents=True)
    header = '---\ntitulo: "Lei Esvaziada"\n---\n'
    source.write_text(header + "Art. 1º Texto antigo.\n", encoding="utf-8")
    db_path = "dados/federal/lei-esvaziada.md"
    old_passages = "SELECT count(*) FROM passages p JOIN laws l ON l.id = p.law_id WHERE l.path = %s"
    with connection() as conn:
        init_db(conn)
        try:
            assert index_file(conn, source, tmp_path / "dados") == ("indexed", 1)
            source.write_text(header, encoding="utf-8")
            assert index_file(conn, source, tmp_path / "dados") == ("empty", 0)
            assert conn.execute(old_passages, (db_path,)).fetchone()[0] == 0
        finally:
            conn.execute("DELETE FROM laws WHERE path = %s", (db_path,))
