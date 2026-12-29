"""Confere se as leis e os artigos citados numa resposta estão nos trechos recuperados.

Módulo puro: lê o texto da resposta e os trechos (os mesmos que foram ao modelo) e separa as citações em
encontradas e não encontradas. "Encontrada" quer dizer que o dispositivo está nos trechos, não que a frase
da resposta sobre ele esteja certa. Na dúvida, não encontrada: absência aqui não prova que a norma não existe,
por isso frase negativa ("o art. 999 não existe") é tratada como qualquer outra citação.

Não confere incisos, alíneas, súmulas, julgados nem lei citada só pelo apelido fora de app/referencia.py.
"""
import re
import unicodedata
from dataclasses import dataclass

from .referencia import CC, CF, CLT, LAWS, article_of

# Quantos trechos, e quanto de cada um, o modelo recebe. search._context usa os mesmos limites.
MAX_SOURCES = 8
MAX_TEXT = 3000

CF_KEY = ("cf", "")


def _key(path):
    """Norma conhecida vira (tipo, número), a mesma chave de quem a cita pelo número."""
    if path == CF:
        return CF_KEY
    return ("decreto-lei" if "/decretos-lei/" in path else "lei", LAWS[path][1])


NAMES = {_key(path): name for path, (name, _, _) in LAWS.items()}
PATH_BY_NAME = {name: path for path, (name, _, _) in LAWS.items()}
_BY_NUMBER = {law[1]: path for path, law in LAWS.items()}
PATH_BY_SIGLA = {sigla: _BY_NUMBER[number] for sigla, number in (
    ("CDC", "8078"), ("CPC", "13105"), ("CPP", "3689"), ("CP", "2848"), ("ECA", "8069"), ("CTB", "9503"),
    ("LGPD", "13709"))}
PATH_BY_SIGLA.update({"CC": CC, "CLT": CLT, "CF": CF, "CRFB": CF, "ADCT": CF})

# Os textos chegam sem acento (_clean). Siglas só em maiúsculas: "cf." quer dizer "confira".
SIGLA = re.compile(r"\b(" + "|".join(sorted(PATH_BY_SIGLA, key=len, reverse=True)) + r"|CTN)\b(?:/(?:19)?88)?")
NAMED = [(re.compile(rf"(?i)\b(?:{alias})\b(?! militar| estadual)"), path)
         for path, (_, _, alias) in LAWS.items() if alias and path != CF]
# Os apelidos curtos de LAWS ("cc", "cp") ignoram maiúsculas; aqui quem cuida deles é SIGLA.
SHORT_WORDS = {"cf", "crfb", "cc", "cdc", "cpc", "clt", "cp", "cpp", "eca", "lgpd", "ctb"}
CONSTITUTION = re.compile(
    # Com maiúscula: "constituição em mora" e "constituição do crédito" não são a Constituição.
    r"\b(?:(?:Constituicao|CONSTITUICAO)(?!(?i: estadual| do estado))"
    r"(?i:(?: federal| da republica(?: federativa do brasil)?)?)(?: de (\d{4}))?"
    r"|(?i:ato das disposicoes constitucionais transitorias))\b")
OTHER_CODE = re.compile(r"\b(?:Codigo|Estatuto)(?: (?:de |da |do )?[A-Z][A-Za-z]+)+")

KINDS = (r"(?i:lei complementar|leis complementares|decreto-lei|decretos-leis|decreto lei|emenda constitucional|"
         r"medida provisoria|instrucao normativa|resolucao|portaria|decreto|leis|lei)|LC|DL|EC|MP")
KIND_NAMES = {"lei": "lei", "leis": "lei", "lc": "lc", "lei complementar": "lc", "leis complementares": "lc",
              "dl": "decreto-lei", "decreto-lei": "decreto-lei", "decretos-leis": "decreto-lei",
              "decreto lei": "decreto-lei", "decreto": "decreto", "ec": "ec", "emenda constitucional": "ec",
              "mp": "mp", "medida provisoria": "mp", "resolucao": "resolucao", "portaria": "portaria",
              "instrucao normativa": "in"}
KIND_LABELS = {"lei": "Lei", "lc": "Lei Complementar", "decreto-lei": "Decreto-Lei", "decreto": "Decreto",
               "ec": "Emenda Constitucional", "mp": "Medida Provisória", "resolucao": "Resolução",
               "portaria": "Portaria", "in": "Instrução Normativa"}
YEAR = r"(?:\s*/\s*(\d{4}|\d{2})\b|,? de (?:\d{1,2}[º°o]? de [a-z]+ de |\d{1,2}[./]\d{1,2}[./])?(\d{4})\b)?"
LAW_NUMBER = r"(\d{1,3}(?:\.\d{3})+|\d+)"
# "a lei 14 anos depois" não cita norma.
UNIT = r"(?:dias?|mes(?:es)?|anos?|horas?|vezes|salarios?|reais|mil)\b"
NUMBERED = re.compile(rf"\b({KINDS})\s*(?i:(?:federal|estadual|municipal)\s*)?(?i:n\s*[º°o]?\s*\.?\s*)?"
                      + LAW_NUMBER + r"(?![\d%])(?!\s*" + UNIT + ")" + YEAR)
NEXT_NUMBER = re.compile(r"(?i)\s*(?:,|\be\b|\bou\b)\s*(?:n\s*[º°o]?\s*\.?\s*)?(\d{1,3}(?:\.\d{3})+|\d{4,5})(?![\d%])" + YEAR)

NUMBER = r"(\d{1,3}(?:\.\d{3})+|\d{1,4})(?!\d)\s*(?:[º°ª]|o\b)?(?:-([A-Za-z]{1,2})\b)?"
ARTICLE = re.compile(r"(?i)\b(art(?:igo)?s?)\b\.?\s*(?:n[º°.]*\s*)?" + NUMBER)
PARAGRAPH = r"(?:§§?\s*(\d+)\s*[º°o]?|[Pp]aragrafo (unico))"
# Parágrafo, inciso, alínea e caput entre um artigo e o que vem depois dele.
SUBDEVICE = re.compile(
    r"\s*,?\s*(?:e |ou )?(?:" + PARAGRAPH + r"|[Pp]aragrafo \d+\s*[º°o]?|"
    r"(?:[Ii]ncisos? )?[IVXL]+\b(?:\s*(?:a|e|ate|-|–)\s*[IVXL]+\b)*|"
    r"[Ii]ncisos? [ivxl]+\b|[Aa]lineas? [\"'“‘]?[a-z]\b[\"'”’]?|[\"“'‘][a-z][\"”'’]|caput)")
# "§§ 1º e 2º": os números seguintes também são parágrafos, não artigos.
MORE_PARAGRAPHS = re.compile(r"\s*(?:,|e\b|a\b|ou\b)\s*(\d+)\s*[º°]")
CONTINUATION = re.compile(r"(?i)\s*(,\s*e\b|,\s*ou\b|,|\be\b|\bou\b|\ba\b|\bate\b|-|–)\s*(?:o |ao )?" + NUMBER)
NOT_AN_ARTICLE = re.compile(r"(?i)\s*(?:%|" + UNIT + ")")
BEFORE_PARAGRAPH = re.compile(PARAGRAPH + r"\s*,?\s*(?:(?:inciso )?[IVXL]+\s*,?\s*)?do\s*$")
# "art. 5º do CDC", "art. 5º, CF", "art. 5º (Lei 8.078)"
AFTER = re.compile(r"(?i)\s*[,/(–-]?\s*(?:(?:todos |ambos )?(?:d[aoe]s?|n[ao]s?)\s+)?(?:(?:propri|referid|citad)[ao]\s+)?")
# "art. 5º desta Lei", "do mesmo Código"
SAME_LAW = re.compile(r"(?i)\s*,?\s*(?:dest[ea]|dess[ea]|(?:d[ao]|n[ao]) (?:mesm|referid|citad)[ao]) (?:lei|codigo|decreto|estatuto|diploma)\b")
# "CDC, art. 6º", "Código Civil (art. 186)"
ADJACENT = re.compile(r"(?i)\s*[,(:–-]?\s*(?:(?:e[mn] |no )(?:seus? )?|seus? |o |os )?")
SENTENCE_END = re.compile(r"\n|[.!?;](?=\s+[A-Z])")
MAX_RANGE = 200


@dataclass(frozen=True)
class Law:
    start: int
    end: int
    key: tuple
    year: str = ""


@dataclass(frozen=True)
class Article:
    start: int
    numbers: tuple      # ("5",) ou ("124", "128") num intervalo
    paragraphs: tuple   # ("2",), ("unico",) ou ()
    law: tuple | None   # (tipo, número) ou None quando a frase não diz de que norma é
    year: str = ""


def _clean(text):
    """Tira marcação, links e acentos, sem mexer em maiúsculas nem em quebras de linha."""
    text = re.sub(r"\[([^\[\]]*)\]\(https?:[^)]*\)", r"\1", text or "")   # link em markdown vira só o texto
    text = re.sub(r"\s*\[\d{1,2}\]", "", text)                                # marcador de trecho: "[1]"
    text = re.sub(r"https?://\S+", " ", text)
    text = re.sub(r"[*_`]+|^\s*#+", "", text, flags=re.MULTILINE)
    text = unicodedata.normalize("NFD", text)
    text = "".join(char for char in text if unicodedata.category(char) != "Mn")
    return re.sub(r"[^\S\n]+", " ", text)


def _year(*values):
    value = next((v for v in values if v), "")
    if len(value) == 2:
        value = ("19" if int(value) > 40 else "20") + value
    return value


def law_mentions(text):
    """Normas citadas no texto já limpo, em ordem. A mais longa vence quando duas se sobrepõem."""
    found = []
    for m in NUMBERED.finditer(text):
        kind = KIND_NAMES[m.group(1).lower()]
        found.append(Law(m.start(), m.end(), (kind, str(int(m.group(2).replace(".", "")))), _year(*m.group(3, 4))))
        if m.group(1).lower().startswith(("leis", "decretos")):
            end = m.end()
            while more := NEXT_NUMBER.match(text, end):
                found.append(Law(more.start(1), more.end(), (kind, more.group(1).replace(".", "")),
                                 _year(*more.group(2, 3))))
                end = more.end()
    for m in CONSTITUTION.finditer(text):
        found.append(Law(m.start(), m.end(), CF_KEY, m.group(1) or ""))
    for regex, path in NAMED:
        found += [Law(m.start(), m.end(), _key(path)) for m in regex.finditer(text)
                  if m.group(0).lower() not in SHORT_WORDS]
    for m in SIGLA.finditer(text):
        sigla = m.group(1)
        key = _key(PATH_BY_SIGLA[sigla]) if sigla in PATH_BY_SIGLA else ("nome", "codigo tributario nacional")
        found.append(Law(m.start(), m.end(), key))
    # O nome genérico entra por último: norma conhecida vence mesmo se ele for mais longo ("Código Civil Brasileiro").
    other = [Law(m.start(), m.end(), ("nome", m.group(0).lower())) for m in OTHER_CODE.finditer(text)]
    chosen = []
    for law in sorted(found, key=lambda item: item.start - item.end) + other:
        if all(law.end <= kept.start or law.start >= kept.end for kept in chosen):
            chosen.append(law)
    return sorted(chosen, key=lambda item: item.start)


def _number(digits, suffix):
    return str(int(digits.replace(".", ""))) + (f"-{suffix.upper()}" if suffix else "")


def _subdevices(text, position):
    """Pula parágrafos, incisos e alíneas; devolve onde parou e os parágrafos vistos."""
    paragraphs = ()
    while m := SUBDEVICE.match(text, position):
        position = m.end()
        if number := m.group(1) or m.group(2):
            paragraphs += (number,)
            while "§§" in m.group(0) and (more := MORE_PARAGRAPHS.match(text, position)):
                paragraphs += (more.group(1),)
                position = more.end()
    return position, paragraphs


def article_mentions(text, laws, own=None):
    """Artigos citados. Com `own`, o texto é de um trecho do acervo: artigo sem norma é da própria norma."""
    found = []
    for m in ARTICLE.finditer(text):
        plural = m.group(1).lower().endswith("s")
        position, paragraphs = _subdevices(text, m.end())
        items = [[(_number(m.group(2), m.group(3)),), paragraphs]]
        while more := CONTINUATION.match(text, position):
            separator = more.group(1).lower()
            # "art. 5º, 30 dias depois" não é lista: no singular, só "e 6º".
            if not plural and not re.match(r"(?i)\s*(?:e|ou) \d+\s*[º°]", text[position:more.end() + 1]):
                break
            if NOT_AN_ARTICLE.match(text, more.end()):
                break
            number = _number(more.group(2), more.group(3))
            position, paragraphs = _subdevices(text, more.end())
            if separator in ("a", "ate", "-", "–") and len(items[-1][0]) == 1:
                items[-1][0] += (number,)
            else:
                items.append([(number,), paragraphs])

        before = BEFORE_PARAGRAPH.search(text, max(0, m.start() - 40), m.start())
        if before:
            items[0][1] = (before.group(1) or before.group(2),)
        law = _law_of(text, laws, m.start(), position, own)
        for numbers, paragraphs in items:
            found.append(Article(m.start(), numbers, paragraphs, law.key if law else own,
                                 law.year if law else ""))
    return found


def _law_of(text, laws, start, end, own):
    previous = [law for law in laws if law.end <= start]
    if SAME_LAW.match(text, end):
        return None if own else (previous[-1] if previous else None)
    after = AFTER.match(text, end).end()
    for law in laws:
        if end <= law.start <= after:
            return law
    if previous:
        nearest = previous[-1]
        if ADJACENT.fullmatch(text, nearest.end, start):
            return nearest
        # Na resposta, vale também a norma citada antes na mesma frase; no trecho do acervo, só a colada.
        if not own and not SENTENCE_END.search(text, nearest.end, start + 1):
            return nearest
    return None


class Evidence:
    """O que os trechos permitem confirmar."""

    def __init__(self, sources):
        self.laws = {}        # chave -> anos conhecidos
        self.articles = {}    # (chave, artigo) -> parágrafos vistos
        for source in sources[:MAX_SOURCES]:
            self._add(source)

    def _law(self, key, year):
        self.laws.setdefault(key, set()).update({year} if year else ())

    def _add(self, source):
        own, year = _source_law(source)
        if own:
            self._law(own, year)
        article = article_of(source.get("article"))
        content = _clean((source.get("text") or "")[:MAX_TEXT])
        notices = [_clean(notice["text"]) for notice in source.get("notices") or []]
        if article:
            seen = self.articles.setdefault((own, article), set())
            for text in (content, *notices):
                seen.update(m.group(1) or m.group(2) for m in re.finditer(PARAGRAPH, text))
        for text in (content, *notices):
            laws = law_mentions(text)
            for law in laws:
                self._law(law.key, law.year)
            for cited in article_mentions(text, laws, own=own or ("", "")):
                numbers = cited.numbers
                if len(numbers) == 2:
                    first, last = (int(n.partition("-")[0]) for n in numbers)
                    if 0 < last - first <= MAX_RANGE:
                        numbers = (*numbers, *map(str, range(first, last + 1)))
                for number in numbers:
                    seen = self.articles.setdefault((cited.law, number), set())
                    seen.update(cited.paragraphs)

    def has_law(self, key, year):
        if key not in self.laws:
            return False
        return not year or not self.laws[key] or year in self.laws[key]

    def has_article(self, law, year, number, paragraphs):
        if law and not self.has_law(law, year):
            return False
        return any(key_number == number and (law is None or key == law)
                   and seen.issuperset(paragraphs)
                   for (key, key_number), seen in self.articles.items())


def _source_law(source):
    """(chave, ano) da norma de onde o trecho saiu."""
    year = str(source.get("date") or "")[:4]
    path = PATH_BY_NAME.get(source.get("law_name"))
    if path:
        return _key(path), "1988" if path == CF else year
    title = law_mentions(_clean(source.get("title") or ""))
    if title:
        return title[0].key, "1988" if title[0].key == CF_KEY else (title[0].year or year)
    kind = KIND_NAMES.get(_clean(source.get("law_type") or "").lower().replace(" ordinaria", ""))
    number = str(source.get("number") or "").replace(".", "")
    return ((kind, number), year) if kind and number else (None, "")


def _law_label(key, year=""):
    name = NAMES.get(key)
    kind, number = key
    if key == CF_KEY:
        return name + (f" de {year}" if year and year != "1988" else "")
    if kind == "nome":
        return number.title().replace("Codigo", "Código")
    if name and not year:
        return name
    number = f"{int(number):,}".replace(",", ".")
    label = f"{KIND_LABELS[kind]} nº {number}" + (f"/{year}" if year else "")
    return f"{name} ({label})" if name else label


def _article_label(cited):
    def ordinal(value):
        digits, _, suffix = value.partition("-")
        label = f"{int(digits)}º" if int(digits) < 10 else f"{int(digits):,}".replace(",", ".")
        return label + (f"-{suffix}" if suffix else "")

    label = ("arts. " if len(cited.numbers) == 2 else "art. ") + " a ".join(map(ordinal, cited.numbers))
    for paragraph in cited.paragraphs:
        label += ", parágrafo único" if paragraph == "unico" else f", § {ordinal(paragraph)}"
    return label + (f", {_law_label(cited.law, cited.year)}" if cited.law else "")


def check_citations(answer, sources):
    """Devolve {"confirmed": [...], "not_found": [...]} com um rótulo por citação, sem repetição."""
    text = _clean(answer)
    evidence = Evidence(sources or [])
    result = {"confirmed": {}, "not_found": {}}
    laws = law_mentions(text)
    for law in laws:
        bucket = "confirmed" if evidence.has_law(law.key, law.year) else "not_found"
        result[bucket][_law_label(law.key, law.year)] = None
    for cited in article_mentions(text, laws):
        # No intervalo, as duas pontas precisam de apoio; os artigos do meio não são conferidos.
        supported = all(evidence.has_article(cited.law, cited.year, number, cited.paragraphs)
                        for number in cited.numbers)
        result["confirmed" if supported else "not_found"][_article_label(cited)] = None
    return {bucket: list(labels) for bucket, labels in result.items()}
