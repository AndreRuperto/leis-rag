"""O trecho guardado chega inteiro à tela e à IA, e nenhum artigo some por causa da grafia da fonte."""
from app.ingest import MAX_PASSAGE, split_passages
from app.search import _context, as_source

END = "**§ 3º** Se o homicídio é culposo: Pena - detenção, de um a três anos."


def _longest_article():
    filler = "**§ 2º** Se o homicídio é cometido por motivo fútil. "
    text = "**Art. 121.** Matar alguém.\n\n" + filler * ((MAX_PASSAGE - 200) // len(filler)) + "\n\n" + END
    (label, content), = split_passages(text)
    assert 4000 < len(content) <= MAX_PASSAGE
    return label, content


def test_long_passage_reaches_the_screen_and_the_model_whole():
    label, content = _longest_article()
    row = dict.fromkeys(("sphere", "uf", "law_type", "number", "law_date", "status", "text_version", "source_url",
                         "collected_at"), "")
    source = as_source(row | {"id": 1, "label": label, "content": content, "path": "dados/x.md", "title": "Lei"}, 1)
    assert source["text"] == content
    assert END in _context([source])


def test_indexed_passages_never_exceed_the_only_limit():
    # É este limite que segura o tamanho do que vai à tela e à IA: não há outro corte depois dele.
    body = "**Art. 1º** Início.\n\n" + "\n\n".join("palavra " * n for n in (10, 900, 624, 625, 626, 3000))
    assert max(len(text) for _, text in split_passages(body)) <= MAX_PASSAGE


def test_article_with_source_typo_gets_its_own_passage():
    body = ("**Art. 196.** (Revogado)\n\nArt. l97. Constranger alguém:\n\n**Art. 198.** Outro.\n\n"
            "**Art. 1.635.** Extingue-se.\n\nArt 1.636. O pai ou a mãe.\n\n**Art. 1.637.** Se o pai abusar.")
    passages = split_passages(body)
    assert [label for label, _ in passages] == ["Art. 196", "Art. 197", "Art. 198", "Art. 1.635", "Art. 1.636",
                                                 "Art. 1.637"]
    assert dict(passages)["Art. 197"].startswith("Art. l97.")   # o texto fica como a fonte publicou


def test_revoked_range_and_mid_sentence_citation_are_not_articles():
    body = "Art. 21. Texto, conforme o\nart. 5º desta Lei.\n\nArts. 22 a 24. (Revogados)\n\nArt. 25. Fim."
    assert "Art. 22" not in [label for label, _ in split_passages(body)]
