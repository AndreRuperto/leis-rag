"""Trava contra citação inventada: o que não está nos trechos não sai como confirmado."""
from contextlib import contextmanager
from types import SimpleNamespace

import psycopg
import pytest

from app.citacoes import check_citations
from app import search as search_module
from app.search import answer_with_evidence


@pytest.fixture(autouse=True)
def no_database(monkeypatch):
    @contextmanager
    def refused():
        raise psycopg.OperationalError("sem banco neste teste")
        yield
    monkeypatch.setattr(search_module, "connection", refused)


def source(article, text, *, law_name=None, title="", number="", date="", notices=()):
    return {"article": article, "text": text, "law_name": law_name, "title": title, "number": number,
            "date": date, "notices": [{"text": t, "source_url": ""} for t in notices]}


CDC = source("Art. 6º", "**Art. 6º** São direitos básicos do consumidor: I - a proteção da vida;",
             law_name="Código de Defesa do Consumidor", title="Lei nº 8.078 de 11/09/1990", number="8078",
             date="1990-09-11")
CDC_5 = source("Art. 5º", "**Art. 5º** Para a execução da Política. § 1º Os Estados. § 2º (Vetado).",
               law_name="Código de Defesa do Consumidor", title="Lei nº 8.078 de 11/09/1990", number="8078",
               date="1990-09-11")
CC = source("Art. 1.021", "**Art. 1.021.** Salvo estipulação que determine época própria, o sócio pode examinar.",
            law_name="Código Civil", title="Lei nº 10.406 de 10/01/2002", number="10406", date="2002-01-10")
CF = source("Art. 5º", "Art. 5º Todos são iguais perante a lei. § 1º As normas. § 2º Os direitos.",
            law_name="Constituição Federal", title="Constituição da República Federativa do Brasil de 1988")
CPC = source("Art. 300", "**Art. 300.** A tutela de urgência será concedida, observada a Lei nº 9.099, de 1995, "
             "nos termos dos arts. 5º, inciso XXXII, 170, inciso V, da Constituição Federal e do art. 48.",
             law_name="Código de Processo Civil", title="Lei nº 13.105 de 16/03/2015", number="13105",
             date="2015-03-16")
ALL = [CDC, CDC_5, CC, CF, CPC]


@pytest.mark.parametrize("answer", [
    "Segundo o art. 6º do CDC, há proteção da vida.",
    "O artigo 6 do Código de Defesa do Consumidor garante isso.",
    "Ver o Art. 6º da Lei nº 8.078/1990.",
    "Ver a Lei 8078, art. 6º.",
    "A Lei n. 8.078, de 11 de setembro de 1990, no art. 6º, garante.",
    "No CDC, o art. 6º lista os direitos.",
    "Os arts. 5º e 6º do CDC tratam disso.",
    "Os arts. 5º a 6º do CDC tratam disso.",
    "O art. 1.021 do Código Civil permite o exame.",
    "O art. 1021 do CC permite o exame.",
    "O art. 1.021 do **Código Civil** permite o exame.",
    "Pelo art. 5º, § 2º, II, da CF, os direitos se somam.",
    "É o que diz o § 2º do art. 5º da Constituição Federal.",
    "O art. 5º, § 2º, da Constituição de 1988 confirma.",
    # Dispositivos que aparecem dentro do texto de um trecho recuperado.
    "A Lei nº 9.099/1995 é mencionada no art. 300 do CPC.",
    "O art. 170, V, da CF é citado.",
    "O art. 48 do CPC também aparece.",
    # Formatos comuns em resposta de IA.
    "O art. 6º, caput e incisos I a III, do CDC.",
    "Consulte o [art. 6º](https://www.planalto.gov.br/ccivil_03/leis/l8078.htm) do CDC.",
    "O art. 6º [1] do CDC.",
    "O art. 5º, §§ 1º e 2º, da CF.",
    "O Código Civil Brasileiro, no art. 1.021, permite.",
    "A lei 14 anos depois, como diz o art. 6º do CDC.",
])
def test_supported_citations_pass(answer):
    result = check_citations(answer, ALL)
    assert result["confirmed"] and not result["not_found"], result


@pytest.mark.parametrize("answer,missing", [
    ("O art. 999 do CDC garante indenização.", "art. 999, Código de Defesa do Consumidor"),
    ("A Lei nº 12.345/2010 garante indenização.", "Lei nº 12.345/2010"),
    ("A Lei Complementar nº 8.078 garante indenização.", "Lei Complementar nº 8.078"),
    ("A LC 101 limita o gasto.", "Lei Complementar nº 101"),
    ("O Decreto nº 7.962 regula a oferta.", "Decreto nº 7.962"),
    ("A Lei 8.078/1995 é o código.", "Código de Defesa do Consumidor (Lei nº 8.078/1995)"),
    ("Aplica-se a CLT.", "CLT"),
    ("O Código Eleitoral trata disso.", "Código Eleitoral"),
    # O número existe num trecho, mas de outra norma.
    ("O art. 1.021 do CDC garante o exame.", "art. 1.021, Código de Defesa do Consumidor"),
    ("Os arts. 6º e 77 do CDC garantem.", "art. 77, Código de Defesa do Consumidor"),
    ("Os arts. 6º a 90 do CDC garantem.", "arts. 6º a 90, Código de Defesa do Consumidor"),
    ("O art. 5º, § 9º, da CF garante.", "art. 5º, § 9º, Constituição Federal"),
    ("O art. 999 garante indenização.", "art. 999"),
    ("O art. 5º, §§ 1º e 9º, da CF.", "art. 5º, § 1º, § 9º, Constituição Federal"),
    ("O art. 6º do Código Penal Militar.", "art. 6º, Código Penal Militar"),
])
def test_invented_citations_are_reported(answer, missing):
    assert missing in check_citations(answer, ALL)["not_found"]


def test_negative_sentence_is_still_unsupported():
    """Falta nos trechos não prova que o artigo não existe: a frase negativa também fica sem apoio."""
    assert check_citations("O art. 999 do Código Civil não existe.", ALL)["not_found"] == [
        "art. 999, Código Civil"]


@pytest.mark.parametrize("answer", [
    "O consumidor tem 30 dias para reclamar, conforme a boa-fé.",
    "A constituição em mora depende de aviso. Cf. a doutrina.",
])
def test_answer_without_citation(answer):
    assert check_citations(answer, ALL) == {"confirmed": [], "in_collection": [], "not_found": []}


def test_number_after_article_is_not_another_article():
    assert check_citations("Pelo art. 6º do CDC, 30 dias bastam.", ALL)["not_found"] == []
    assert check_citations("Ver arts. 5º e 6º do CDC e 90 dias de prazo.", ALL)["not_found"] == []


def test_only_the_first_passages_count():
    hidden = source("Art. 77", "x", law_name="Código Civil")
    assert check_citations("Art. 77 do CC.", [CC] * 8 + [hidden])["not_found"]


def test_whole_passage_on_screen_counts():
    """O § 8º do art. 477 da CLT fica depois dos 3.000 caracteres que vão ao modelo, mas está na tela."""
    long = source("Art. 477", "a" * 3079 + " § 8º A inobservância sujeitará o infrator à multa.", law_name="CLT")
    assert check_citations("Multa do art. 477, § 8º, da CLT.", [long])["not_found"] == []


ADCT_10 = source("Art. 10", "Art. 10. Até que seja promulgada a lei complementar.",
                 law_name="ADCT (Constituição Federal)", title="Constituição da República Federativa do Brasil de 1988")
CF_10 = source("Art. 10", "Art. 10. É assegurada a participação dos trabalhadores.", law_name="Constituição Federal")


@pytest.mark.parametrize("cited", ["ADCT", "Ato das Disposições Constitucionais Transitórias"])
def test_adct_is_not_the_constitution(cited):
    answer = f"A gestante tem estabilidade (art. 10, II, “b”, do {cited})."
    assert check_citations(answer, [CF_10])["not_found"] == ["ADCT", "art. 10, ADCT"]
    assert check_citations(answer, [ADCT_10])["not_found"] == []
    assert "art. 10, Constituição Federal" in check_citations("O art. 10 da CF.", [ADCT_10])["not_found"]


class FakeCollection:
    """Acervo com o art. 331 do CP e os arts. 1.845 e 1.846 do CC."""
    laws = {("decreto-lei", "2848"): "1940", ("lei", "10406"): "2002"}
    articles = {(("decreto-lei", "2848"), "331"): "Art. 331 - Desacatar funcionário público.",
                (("lei", "10406"), "42"): "Art. 42. Outro assunto.",
                (("lei", "10406"), "1845"): "Art. 1.845. São herdeiros necessários. § 1º Teste.",
                (("lei", "10406"), "1846"): "Art. 1.846. Pertence aos herdeiros."}

    def has_law(self, key, year):
        return key in self.laws and (not year or self.laws[key] == year)

    def article(self, key, number):
        text = self.articles.get((key, number))
        return text and (text, {"article": number, "text": text})


@pytest.mark.parametrize("answer,found", [
    ("Desacato é crime (art. 331 do Código Penal).", ["art. 331, Código Penal"]),
    ("Pelo Código Civil:\n\n- os filhos são herdeiros necessários (art. 1.845);\n- metade é a legítima (art. 1.846).",
     ["art. 1.845, Código Civil", "art. 1.846, Código Civil"]),
    ("Ver os arts. 1.845 a 1.846 do CC.", ["arts. 1.845 a 1.846, Código Civil"]),
    ("Ver o art. 1.845, § 1º, do CC.", ["art. 1.845, § 1º, Código Civil"]),
])
def test_article_outside_search_but_in_collection(answer, found):
    result = check_citations(answer, [CDC], FakeCollection())
    assert result["not_found"] == [] and result["confirmed"] == []
    assert [item["citation"] for item in result["in_collection"] if item["sources"]] == found


@pytest.mark.parametrize("answer,missing", [
    ("O art. 999 do Código Penal.", "art. 999, Código Penal"),
    ("O art. 1.845, § 9º, do CC.", "art. 1.845, § 9º, Código Civil"),
    ("Os arts. 1.845 a 1.999 do CC.", "arts. 1.845 a 1.999, Código Civil"),
    ("O Código Civil de 2002 vale. A Lei 10.406/1999, art. 1.845.", "art. 1.845, Código Civil (Lei nº 10.406/1999)"),
    ("A Lei nº 12.345/2010.", "Lei nº 12.345/2010"),
    # A frase diz a norma, que não é conhecida: não vale o art. 42 do Código Civil citado antes.
    ("O Código Civil trata do sossego. É contravenção (art. 42 da Lei das Contravenções Penais).", "art. 42"),
])
def test_missing_even_in_collection(answer, missing):
    assert missing in check_citations(answer, [CDC], FakeCollection())["not_found"]


def test_notice_text_counts_as_evidence():
    revoked = source("Art. 757", "Pelo contrato de seguro.", law_name="Código Civil",
                     notices=["Artigo revogado. Os contratos seguem a Lei 15.040/2024 (art. 133)."])
    assert not check_citations("Revogado pelo art. 133 da Lei nº 15.040/2024.", [revoked])["not_found"]


def fake_openai(monkeypatch, text, *, web=False):
    import openai

    annotations = [SimpleNamespace(type="url_citation", url="https://www.planalto.gov.br/x", title="P")]
    response = SimpleNamespace(output_text=text,
                               output=[SimpleNamespace(content=[SimpleNamespace(annotations=annotations)])])

    class FakeClient:
        def __init__(self, **_kwargs):
            self.responses = self

        def create(self, **_kwargs):
            return response

    monkeypatch.setattr(openai, "OpenAI", FakeClient)
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("LEGAL_WEB_SEARCH_ENABLED", "1" if web else "0")


def test_correct_answer_is_published_unchanged(monkeypatch):
    fake_openai(monkeypatch, "O art. 6º do CDC protege a vida.")
    result = answer_with_evidence("pergunta", [CDC], research_mode="acervo")
    assert result["answer"] == "O art. 6º do CDC protege a vida."
    assert result["citation_check"]["status"] == "confirmada"
    assert result["warning"] is None


def test_invented_article_is_not_published_as_grounded(monkeypatch):
    fake_openai(monkeypatch, "O art. 999 do CDC garante indenização em dobro.")
    result = answer_with_evidence("pergunta", [CDC], research_mode="acervo")
    assert result["answer"].startswith("ATENÇÃO")
    assert "art. 999, Código de Defesa do Consumidor" in result["answer"].split("\n\n")[0]
    assert result["citation_check"]["status"] == "sem_apoio"
    assert result["warning"]


def test_answer_without_citation_is_marked(monkeypatch):
    fake_openai(monkeypatch, "Guarde o comprovante.")
    result = answer_with_evidence("pergunta", [CDC], research_mode="acervo")
    assert result["answer"] == "Guarde o comprovante."
    assert result["citation_check"]["status"] == "sem_citacoes"


@pytest.mark.parametrize("mode", ["hybrid", "web"])
def test_web_mode_signals_without_rewriting(monkeypatch, mode):
    text = "O art. 6º do CDC e a Lei nº 14.181/2021 tratam disso."
    fake_openai(monkeypatch, text, web=True)
    result = answer_with_evidence("pergunta", [CDC], research_mode=mode)
    assert result["answer"] == text
    assert result["citation_check"]["status"] == "nao_verificada"
    assert "Lei nº 14.181/2021" in result["citation_check"]["not_found"]
    assert "não foram conferidas" in result["warning"]
    # No modo web o acervo não foi ao modelo, então não confirma nada.
    assert bool(result["citation_check"]["confirmed"]) is (mode == "hybrid")


def test_article_in_collection_has_no_alarm(monkeypatch):
    text = "Desacato é crime (art. 331 do Código Penal)."
    fake_openai(monkeypatch, text)

    @contextmanager
    def fake_connection():
        yield SimpleNamespace()
    monkeypatch.setattr(search_module, "connection", fake_connection)
    monkeypatch.setattr(search_module, "Collection", lambda _conn: FakeCollection())
    result = answer_with_evidence("pergunta", [CDC], research_mode="acervo")
    assert (result["answer"], result["warning"]) == (text, None)
    assert result["citation_check"]["status"] == "no_acervo"

    fake_openai(monkeypatch, "O art. 999 do Código Penal.")
    result = answer_with_evidence("pergunta", [CDC], research_mode="acervo")
    assert result["answer"].startswith("ATENÇÃO: não encontrei no acervo: art. 999, Código Penal.")
