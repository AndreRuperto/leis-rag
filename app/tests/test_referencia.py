import pytest

from app.referencia import CC, CF, CLT, LAWS, article_of, labels, law_name, order_occurrences, references

CP = "dados/federal/decretos-lei/1940/del-2848-1940-12-07.md"
CPP = "dados/federal/decretos-lei/1941/del-3689-1941-10-03.md"
CDC = "dados/federal/leis-ordinarias/1990/lei-8078-1990-09-11.md"


@pytest.mark.parametrize("question, expected", [
    ("art. 473 da CLT", [(CLT, "473")]),
    ("art. 121 do código penal", [(CP, "121")]),
    ("artigo 155 do Código Penal", [(CP, "155")]),
    ("artigo 155 do Código de Processo Penal", [(CPP, "155")]),
    ("artigo 186 do Código Civil", [(CC, "186")]),
    ("artigo 49 do Código de Defesa do Consumidor", [(CDC, "49")]),
    ("código penal, art. 121-A", [(CP, "121-A")]),
    ("Art. 1.829 do CC", [(CC, "1829")]),
    ("art. 1829 do código civil", [(CC, "1829")]),
    ("art. 5º, inciso X, da CF/88", [(CF, "5")]),
    ("art 5o da constituição federal", [(CF, "5")]),
    ("§ 1º do art. 473 da CLT", [(CLT, "473")]),
    ("art. 49 da Lei nº 8.078", [(CDC, "49")]),
    ("CC 186", [(CC, "186")]),
    ("121 do CP", [(CP, "121")]),
    ("art. 157 do CP e art. 5º da CF", [(CP, "157"), (CF, "5")]),
    ("CDC, art. 6º e CC, art. 186", [(CDC, "6"), (CC, "186")]),
    ("CDC art. 6º, CC art. 186", [(CDC, "6"), (CC, "186")]),
    ("art. 6 CDC, art. 186 CC", [(CDC, "6"), (CC, "186")]),
    ("CP, art. 157 e CF, art. 5º, inciso X", [(CP, "157"), (CF, "5")]),
])
def test_article_and_law(question, expected):
    assert [(path, article) for path, article, _ in references(question)] == expected


@pytest.mark.parametrize("question", [
    "art. 121",                                     # sem a lei, não dá para saber de qual é
    "o que diz o código penal sobre furto",
    "artigo 5 da lei 14.133 que mudou o código penal",   # a lei pedida não está na lista
    "tenho 30 dias para devolver pelo CDC",
    "quantos dias de aviso prévio",
    "licença-paternidade do servidor público",
])
def test_other_questions_keep_the_usual_search(question):
    assert references(question) == []


def test_paternity_leave_points_to_the_clt_article():
    assert references("quantos dias de licença-paternidade") == [(CLT, "473", True)]
    assert references("licença paternidade 2027") == [(CLT, "473", True)]


def test_labels_match_what_the_importer_writes():
    assert "Art.5º" in labels("5")
    assert {"Art.1.829", "Art.1829"} <= set(labels("1829"))
    assert "Art.121-A" in labels("121-A")
    assert [article_of(x) for x in ("Art. 5º", "Art. 1.829 (parte 2)", "Art. 121-A", "Introdução")] == [
        "5", "1829", "121-A", ""]


def test_repeated_article_keeps_parts_together():
    rows = [{"label": x, "n": n} for n, x in enumerate(["Art. 5º", "Art. 5º (parte 2)", "Art. 5º"])]
    assert [r["n"] for r in order_occurrences(rows, last=False)] == [0, 1, 2]
    assert [r["n"] for r in order_occurrences(rows, last=True)] == [2, 0, 1]
    assert references("art. 10 do ADCT") == [(CF, "10", True)]


def test_names_shown_on_the_card():
    assert law_name(CDC) == "Código de Defesa do Consumidor"
    assert law_name("dados/federal/outra.md") is None
    assert all(name for name, _, _ in LAWS.values())
