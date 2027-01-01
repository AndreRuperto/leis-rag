"""Avisos de vigência conferidos à mão, para quando o texto coletado ficou para trás da lei.

Cada aviso aparece junto do artigo no resultado e vai também no contexto da IA. Não altera o texto
coletado. Aviso ligado a uma coleta antiga some sozinho quando a lei for recoletada com o texto novo.
Fontes oficiais conferidas em 27/12/2026 no Planalto.
"""
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

from .referencia import CC, CF, CLT, PREV, article_of

PLANALTO = "https://www.planalto.gov.br/ccivil_03/_ato2023-2026/"
LEI_SEGUROS = PLANALTO + "2024/lei/L15040.htm"
LEI_PATERNIDADE = PLANALTO + "2026/Lei/L15371.htm"
LEI_PRESCRICAO = PLANALTO + "2026/lei/l15579.htm"
VIRADA = date(2027, 1, 1)
ANTES_DA_PATERNIDADE = "Vide Lei nº 15.371"   # a fonte ainda mostra o texto anterior e só remete à lei nova
BRASILIA = timezone(timedelta(hours=-3))   # fixo: a imagem slim não traz a lista de fusos


@dataclass(frozen=True)
class Notice:
    path: str
    articles: frozenset
    text: str
    source_url: str
    status: str | None = None            # troca a situação do cartão quando o artigo inteiro caiu
    since: date | None = None            # mostra a partir deste dia
    until: date | None = None            # mostra antes deste dia
    collected_before: date | None = None  # só para texto coletado antes deste dia
    old_mark: str | None = None          # ou para texto que ainda traz esta marca: a fonte pode recoletar sem mudar o artigo
    contains: str | None = None          # separa o ADCT da Constituição, que repetem números


def _articles(*items):
    return frozenset(str(item) for item in items)


_PRAZOS = ("10 dias a partir de 01/01/2027, 15 a partir de 01/01/2028 e 20 a partir de 01/01/2029, este último "
           "se a meta fiscal for cumprida (Lei 15.371/2026, art. 11). Se a criança tiver deficiência, mais 1/3 (art. 12).")
_CLT_ALTERADOS = _articles(131, 134, "391-A", 392, "392-A", "392-B", "392-D", 393, 592)
_PREV_ALTERADOS = _articles(28, "71-B", 72, "73-A", 80)

NOTICES = (
    Notice(CC, _articles(*range(757, 803)),
           "Artigo revogado. Desde dezembro de 2025, os contratos de seguro seguem a Lei 15.040/2024 (art. 133). "
           "O texto abaixo fica só como histórico.",
           LEI_SEGUROS, status="Revogado pela Lei 15.040/2024"),
    Notice(CC, _articles(206),
           "O inciso II do § 1º (prazo entre segurado e segurador) foi revogado. Desde dezembro de 2025, "
           "vale a Lei 15.040/2024.", LEI_SEGUROS),
    Notice(CC, _articles(206),
           "Falta no texto abaixo o § 6º, em vigor desde 10/12/2026: prescreve em 20 anos, contados dos 18 anos da "
           "vítima, a pretensão de reparação civil de crianças e adolescentes vítimas de crimes contra a dignidade "
           "sexual (Lei 15.579/2026).",
           LEI_PRESCRICAO, since=date(2026, 12, 10), collected_before=date(2026, 12, 10)),
    Notice(CLT, _articles(473),
           "Licença-paternidade: até 31/12/2026 são os 5 dias do inciso III. Depois, " + _PRAZOS,
           LEI_PATERNIDADE, until=VIRADA),
    Notice(CLT, _articles(473),
           "Licença-paternidade: os 5 dias do inciso III valeram até 31/12/2026. Agora os prazos são " + _PRAZOS,
           LEI_PATERNIDADE, since=VIRADA, collected_before=VIRADA, old_mark=ANTES_DA_PATERNIDADE),
    Notice(CLT, _articles(473), "Licença-paternidade: " + _PRAZOS,
           LEI_PATERNIDADE, since=VIRADA),
    Notice(CF, _articles(10),
           "Licença-paternidade: os 5 dias do § 1º valem até 31/12/2026. Depois, " + _PRAZOS,
           LEI_PATERNIDADE, until=VIRADA, contains="licença-paternidade"),
    Notice(CF, _articles(10),
           "Licença-paternidade: os 5 dias do § 1º valeram até a lei tratar do assunto. Agora os prazos são " + _PRAZOS,
           LEI_PATERNIDADE, since=VIRADA, contains="licença-paternidade"),
    *(Notice(path, articles, "Este artigo muda em 01/01/2027 (Lei 15.371/2026, licença-paternidade).",
             LEI_PATERNIDADE, until=VIRADA) for path, articles in ((CLT, _CLT_ALTERADOS), (PREV, _PREV_ALTERADOS))),
    *(Notice(path, articles, "Este artigo mudou em 01/01/2027 (Lei 15.371/2026, licença-paternidade). "
             "O texto abaixo é o anterior.", LEI_PATERNIDADE, since=VIRADA, collected_before=VIRADA,
             old_mark=ANTES_DA_PATERNIDADE)
      for path, articles in ((CLT, _CLT_ALTERADOS), (PREV, _PREV_ALTERADOS))),
)


def today():
    return datetime.now(BRASILIA).date()


def _collected(value):
    try:
        return date.fromisoformat(value or "")
    except ValueError:
        return date.min   # coleta sem data: melhor avisar do que calar


def notices_for(path, label, content="", collected_at=None, day=None):
    """Avisos que valem hoje para o artigo, no máximo um por fonte."""
    article = article_of(label)
    if not article:
        return []
    day, collected, found = day or today(), _collected(collected_at), {}
    for notice in NOTICES:
        if (notice.path == path and article in notice.articles
                and (notice.since is None or day >= notice.since)
                and (notice.until is None or day < notice.until)
                and (notice.collected_before is None or collected < notice.collected_before
                     # Artigo dividido: a marca fica numa parte só, e na dúvida é melhor avisar em todas.
                     or (notice.old_mark is not None and (notice.old_mark in content or "(parte " in label)))
                and (notice.contains is None or notice.contains in content)):
            found.setdefault(notice.source_url, notice)
    return [{"text": n.text, "source_url": n.source_url, "status": n.status} for n in found.values()]
