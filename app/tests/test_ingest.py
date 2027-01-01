"""Testes unitários de parsing sem depender de um PostgreSQL em execução."""
from app.ingest import embedding_texts, parse_document, split_long, split_passages


def test_constitution_articles():
    text = (
        "# Constituição da República Federativa do Brasil de 1988\n\n"
        "## TÍTULO I\n\n"
        "**Art. 1º** A República é um Estado Democrático de Direito.\n\n"
        "I - soberania;\n\n"
        "**Art. 2º** São Poderes da União, independentes e harmônicos.\n"
    )
    doc = parse_document(text, "constituicao.md")
    assert doc["sphere"] == "federal"
    assert doc["law_type"] == "Constituição Federal"
    assert doc["passages"][1][0] == "Art. 1º"
    assert "soberania" in doc["passages"][1][1]
    assert doc["passages"][2][0] == "Art. 2º"


def test_yaml_metadata_and_state():
    text = (
        '---\ntitulo: "Lei nº 123"\ntipo: "Lei Ordinária"\n'
        'numero: "123"\nuf: DF\nfonte: "https://www.sinj.df.gov.br/"\n'
        'situacao: "Em vigor"\n---\n'
        "# Lei 123\n\nArt. 1º Esta lei define um exemplo.\n"
    )
    doc = parse_document(text, "estaduais/DF/leis-ordinarias/2026/123.md")
    assert doc["title"] == "Lei nº 123"
    assert doc["sphere"] == "estadual"
    assert doc["uf"] == "DF"
    assert doc["source_url"] == "https://www.sinj.df.gov.br/"
    assert doc["passages"][-1][0] == "Art. 1º"


def test_source_constitution_without_yaml():
    text = (
        "# Constituição da República Federativa do Brasil de 1988\n\n"
        "> Fonte: [texto compilado do Planalto]"
        "(https://www.planalto.gov.br/ccivil_03/constituicao/constituicaocompilado.htm)\n\n"
        "**Art. 5º** Todos são iguais perante a lei.\n"
    )
    doc = parse_document(text, "constituicao.md")
    assert doc["source_url"].startswith("https://www.planalto.gov.br/")
    assert doc["passages"][-1][0] == "Art. 5º"


def test_fallback_by_heading():
    sections = split_passages("# Lei\n\n## Disposições gerais\nTexto.\n\n## Regras\nOutro texto.")
    assert len(sections) == 3
    assert sections[-1][0] == "Regras"


def test_long_article_is_not_dropped():
    chunks = split_long("Art. 4º", "A" * 210, max_size=100)
    assert len(chunks) == 3
    assert "".join(text for _, text in chunks) == "A" * 210
    assert chunks[1][0] == "Art. 4º (parte 2)"


def test_empty_text():
    assert split_passages("") == []


def test_article_number_above_999_keeps_full_label():
    body = "**Art. 999.** A.\n\n**Art. 1.000.** B.\n\n**Art. 1.015-A.** C.\n\n**Art. 1.829** D."
    assert [label for label, _ in split_passages(body)] == [
        "Art. 999", "Art. 1.000", "Art. 1.015-A", "Art. 1.829"
    ]


def test_collection_date_from_header_and_constitution():
    law = "---\ntitulo: Lei\nbaixado_em: {}\n---\nArt. 1º Texto.\n"
    assert parse_document(law.format("2026-10-13"), "federal/a.md")["collected_at"] == "2026-10-13"
    assert parse_document(law.format("ontem"), "federal/a.md")["collected_at"] == ""
    text = "# Constituição\n\n> Fonte: [texto](https://exemplo.br/), obtido em 2026-10-20. Nota.\n\nArt. 1º Texto.\n"
    assert parse_document(text, "constituicao.md")["collected_at"] == "2026-10-20"
    assert parse_document("Art. 1º Documento obtido em 2020-01-01.", "federal/a.md")["collected_at"] == ""


def test_embedding_text_has_law_sections_and_article():
    passages = [("Introdução", "## TÍTULO I — Um\n\n### CAPÍTULO I — A"),
                ("Art. 1º", "**Art. 1º** Primeiro.\n\n### CAPÍTULO II — B"),
                ("Art. 2º", "**Art. 2º** Segundo."),
                ("Art. 2º (parte 2)", "Fim do segundo.\n\n## TÍTULO II — Dois"),
                ("Art. 3º", "**Art. 3º** Terceiro.")]
    first = [text.split("\n")[0] for text in embedding_texts("dados/constituicao.md", "sem uso", passages)]
    assert first == ["Constituição Federal > Introdução",
                     "Constituição Federal > TÍTULO I — Um > CAPÍTULO I — A > Art. 1º",
                     "Constituição Federal > TÍTULO I — Um > CAPÍTULO II — B > Art. 2º",
                     "Constituição Federal > TÍTULO I — Um > CAPÍTULO II — B > Art. 2º",
                     "Constituição Federal > TÍTULO II — Dois > Art. 3º"]
    # Lei fora da lista de nomes usa o título do arquivo, e o trecho continua inteiro no fim.
    assert embedding_texts("dados/estaduais/x.md", "Lei nº 1", [("Art. 1º", "Texto.")]) == ["Lei nº 1 > Art. 1º\nTexto."]


def test_limit_counts_only_what_was_indexed(tmp_path, monkeypatch):
    """Com --limit, cada execução avança: o que já está em dia não gasta o limite."""
    import contextlib
    from types import SimpleNamespace

    from app import ingest

    for name in "abc":
        (tmp_path / f"{name}.md").write_text("Art. 1º Texto.", encoding="utf-8")
    done = []
    conn = SimpleNamespace(commit=lambda: None, rollback=lambda: None)
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setattr("sys.argv", ["ingest", "--path", str(tmp_path), "--limit", "1"])
    monkeypatch.setattr(ingest, "connection", lambda: contextlib.nullcontext(conn))
    monkeypatch.setattr(ingest, "init_db", lambda conn: None)
    monkeypatch.setattr(ingest, "encoder", lambda: None)
    monkeypatch.setattr(ingest, "sync_collection_date", lambda *a: None)
    monkeypatch.setattr(ingest, "is_current", lambda conn, path, root: path.name in done)
    monkeypatch.setattr(ingest, "index_file", lambda conn, path, *a, **k: (done.append(path.name), ("indexed", 1))[1])
    for expected in (1, 2, 3, 3):
        ingest.main()
        assert len(done) == expected
