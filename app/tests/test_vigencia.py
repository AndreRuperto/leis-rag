from datetime import date

import pytest

from app.referencia import CC, CF, CLT
from app.vigencia import NOTICES, notices_for

DEZ, JAN = date(2026, 12, 31), date(2027, 1, 1)


def texts(path, label, day, content="", collected_at="2026-10-13"):
    return [n["text"] for n in notices_for(path, label, content, collected_at, day)]


@pytest.mark.parametrize("label", ["Art. 757", "Art. 780", "Art. 802"])
def test_insurance_articles_are_marked_as_revoked(label):
    found = notices_for(CC, label, collected_at="2026-10-13", day=DEZ)
    assert found[0]["status"] == "Revogado pela Lei 15.040/2024"


def test_neighbours_of_the_insurance_chapter_are_not_marked():
    assert texts(CC, "Art. 756", DEZ) == texts(CC, "Art. 803", DEZ) == []


def test_prescription_article_keeps_its_status_and_gets_two_notices():
    found = notices_for(CC, "Art. 206", collected_at="2026-10-13", day=DEZ)
    assert len(found) == 2 and not any(n["status"] for n in found)
    assert "20 anos" in found[1]["text"]
    assert texts(CC, "Art. 206", date(2026, 12, 9)) == [found[0]["text"]]
    assert len(texts(CC, "Art. 206", JAN, collected_at="2026-12-28")) == 1   # recoletada: já traz o § 6º


def test_paternity_leave_changes_on_the_first_of_january():
    before, after = texts(CLT, "Art. 473", DEZ), texts(CLT, "Art. 473", JAN)
    assert len(before) == len(after) == 1
    assert before[0].startswith("Licença-paternidade: até 31/12/2026 são os 5 dias")
    assert "valeram até 31/12/2026" in after[0]
    for text in before + after:
        assert "10 dias a partir de 01/01/2027, 15 a partir de 01/01/2028 e 20 a partir de 01/01/2029" in text
    recollected = texts(CLT, "Art. 473", JAN, collected_at="2027-01-15")
    assert len(recollected) == 1 and "5 dias" not in recollected[0]


def test_other_clt_articles_warn_until_recollected():
    assert "muda em 01/01/2027" in texts(CLT, "Art. 392", DEZ)[0]
    assert "mudou em 01/01/2027" in texts(CLT, "Art. 392", JAN)[0]
    assert texts(CLT, "Art. 392", JAN, collected_at="2027-01-15") == []


def test_recollected_text_that_did_not_change_keeps_the_warning():
    # Em 01/01/2027 a fonte oficial ainda trazia o texto anterior, só com "Vide Lei nº 15.371".
    old = "**Art. 392.** 120 dias. *(Vide Lei nº 15.371, de 31/3/2026)*"
    assert "é o anterior" in texts(CLT, "Art. 392", JAN, old, "2027-01-15")[0]
    assert "5 dias" in texts(CLT, "Art. 473", JAN, old, "2027-01-15")[0]
    assert "é o anterior" in texts(CLT, "Art. 592 (parte 2)", JAN, "Resto do artigo.", "2027-01-15")[0]
    new = "**Art. 392.** 120 dias. *(Artigo com redação dada pela Lei nº 15.371, de 31/3/2026)*"
    assert texts(CLT, "Art. 392", JAN, new, "2027-01-15") == []


def test_transitional_act_is_told_apart_from_the_constitution():
    assert texts(CF, "Art. 10", DEZ, "É assegurada a participação dos trabalhadores") == []
    assert "até 31/12/2026" in texts(CF, "Art. 10", DEZ, "o prazo da licença-paternidade")[0]


def test_missing_collection_date_still_warns():
    assert len(texts(CC, "Art. 206", DEZ, collected_at=None)) == 2


def test_every_notice_cites_planalto():
    assert all(n.source_url.startswith("https://www.planalto.gov.br/") for n in NOTICES)
