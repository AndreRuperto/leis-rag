"""Reconhece pedidos de artigo ("art. 121 do Código Penal", "CC 186") e aponta o dispositivo exato.

A busca por palavras descarta números e a busca por significado não os entende, então o artigo pedido
pelo número precisa de um caminho próprio. Sem número e lei na pergunta, nada muda na busca.
"""
import re

from .legal_guides import normalize

CF = "dados/constituicao.md"
CC = "dados/federal/leis-ordinarias/2002/lei-10406-2002-01-10.md"
CLT = "dados/federal/decretos-lei/1943/del-5452-1943-05-01.md"
PREV = "dados/federal/leis-ordinarias/1991/lei-8213-1991-07-24.md"

# caminho: (nome no cartão, número da lei, apelidos já sem acento)
LAWS = {
    CF: ("Constituição Federal", "", r"constituicao(?: federal)?|cf(?:/?(?:19)?88)?|crfb"),
    "dados/federal/leis-ordinarias/1990/lei-8078-1990-09-11.md":
        ("Código de Defesa do Consumidor", "8078", r"codigo (?:de defesa )?do consumidor|cdc"),
    CC: ("Código Civil", "10406", r"codigo civil|cc"),
    "dados/federal/leis-ordinarias/2015/lei-13105-2015-03-16.md":
        ("Código de Processo Civil", "13105", r"codigo de processo civil|cpc"),
    CLT: ("CLT", "5452", r"consolidacao das leis do trabalho|clt"),
    "dados/federal/decretos-lei/1940/del-2848-1940-12-07.md": ("Código Penal", "2848", r"codigo penal|cp"),
    "dados/federal/decretos-lei/1941/del-3689-1941-10-03.md":
        ("Código de Processo Penal", "3689", r"codigo de processo penal|cpp"),
    "dados/federal/leis-ordinarias/1990/lei-8069-1990-07-13.md":
        ("Estatuto da Criança e do Adolescente", "8069", r"estatuto da crianca(?: e do adolescente)?|eca"),
    "dados/federal/leis-ordinarias/2006/lei-11340-2006-08-07.md":
        ("Lei Maria da Penha", "11340", r"(?:lei )?maria da penha"),
    "dados/federal/leis-ordinarias/2018/lei-13709-2018-08-14.md":
        ("LGPD", "13709", r"lei geral de protecao de dados(?: pessoais)?|lgpd"),
    "dados/federal/leis-ordinarias/1990/lei-8112-1990-12-11.md": ("Lei dos Servidores Federais", "8112", None),
    "dados/federal/leis-ordinarias/1991/lei-8245-1991-10-18.md":
        ("Lei do Inquilinato", "8245", r"lei do inquilinato"),
    "dados/federal/leis-ordinarias/1997/lei-9503-1997-09-23.md":
        ("Código de Trânsito Brasileiro", "9503", r"codigo de transito(?: brasileiro)?|ctb"),
    "dados/federal/leis-ordinarias/1995/lei-9099-1995-09-26.md":
        ("Lei dos Juizados Especiais", "9099", r"lei dos juizados(?: especiais)?"),
    "dados/federal/leis-ordinarias/2003/lei-10741-2003-10-01.md":
        ("Estatuto da Pessoa Idosa", "10741", r"estatuto d[ao] (?:pessoa )?idos[ao]"),
    PREV: ("Lei de Benefícios da Previdência", "8213", None),
    "dados/federal/leis-ordinarias/2024/lei-15040-2024-12-09.md": ("Lei de Seguros", "15040", None),
}
# Aqui o número se repete no arquivo e o que a pessoa quer vem por último: o decreto que aprova a CLT
# tem arts. 1º e 2º antes dos da CLT, e o ADCT vem depois da Constituição.
ADCT_NAME = "ADCT (Constituição Federal)"
ADCT = "ato das disposicoes constitucionais transitorias|adct"

NUMBER = r"(\d{1,3}(?:\.\d{3})+|\d{1,6})(?!\d)\s*[º°ª]?(?:o\b)?(-[a-z]{1,2}\b)?"
ARTICLE = re.compile(r"\bart(?:igos?|s)?\b\.?\s*(?:n[º°.]*\s*)?" + NUMBER)
LAW_NUMBER = re.compile(r"\b(?:decreto-lei|lei|dl)\s*(?:n[º°o]?\.?\s*)?(\d[\d.]*\d)")
SHORT_ALIAS = r"(?:cf|cdc|cc|cpc|clt|cp|cpp|eca|lgpd|ctb|adct)"
SHORT = re.compile(rf"(?:{SHORT_ALIAS}\s+{NUMBER}|{NUMBER}\s+(?:d[ao]\s+)?{SHORT_ALIAS})")

# Assunto que as palavras do artigo não dizem: a CLT não escreve "licença-paternidade" no art. 473.
TOPICS = ((re.compile(r"\b(?:licenca|salario)[- ]paternidade\b"),
           re.compile(r"\b(?:servidor|servidora|servidores|militar|militares|8\.?112)\b"), (CLT, "473", True)),)


def law_name(path):
    return LAWS[path][0] if path in LAWS else None


def _law_mentions(text):
    """(posição, caminho, último, fim): onde cada lei conhecida é citada na pergunta."""
    found = [(m.start(), CF, True, m.end()) for m in re.finditer(rf"\b(?:{ADCT})\b", text)]
    numbers = {number: path for path, (_, number, _) in LAWS.items() if number}
    for path, (_, _, alias) in LAWS.items():
        if alias:
            found += [(m.start(), path, path == CLT, m.end()) for m in re.finditer(rf"\b(?:{alias})\b", text)]
    for m in LAW_NUMBER.finditer(text):
        path = numbers.get(m.group(1).replace(".", ""))
        # Lei citada pelo número e fora da lista também conta: o artigo é dela, não do código citado ao lado.
        found.append((m.start(), path, path == CLT, m.end()))
    return sorted(found, key=lambda item: item[0])


def _law_of(text, laws, start, end):
    """A lei do artigo em text[start:end]: a que vem depois, menos em "CDC, art. 6º e CC", em que é a de antes."""
    following = next((law for law in laws if law[0] >= start), None)
    previous = next((law for law in reversed(laws) if law[3] <= start), None)
    if following and previous:
        between = text[end:following[0]]
        joined = not between.strip() or re.search(r"\b[dn][ao]s?\s*$", between)   # "art. 6 CC", "art. 6 da lei"
        if not joined and not text[previous[3]:start].strip(" ,:;-"):
            return previous
    return following or laws[-1]


def asked_articles(question, limit=3):
    """Lista de (caminho, artigo, último) que a pessoa pediu pelo número, na ordem em que aparecem."""
    text = normalize(question)
    found = []
    laws = _law_mentions(text)
    if laws:
        articles = [(m.start(), m.group(1), m.group(2), m.end()) for m in ARTICLE.finditer(text)]
        short = SHORT.fullmatch(text.strip(" ?.!"))
        if not articles and short:
            groups = [g for g in short.groups()]
            articles = [(0, groups[0] or groups[2], groups[1] if groups[0] else groups[3], 0)]
        for position, number, suffix, end in articles:
            _, path, last, _ = _law_of(text, laws, position, end)
            if path:
                found.append((path, number.replace(".", "") + (suffix or "").upper(), last))
    return list(dict.fromkeys(found))[:limit]


def references(question, limit=3):
    """Os artigos pedidos pelo número e os que o assunto aponta sozinho (TOPICS)."""
    text = normalize(question)
    found = asked_articles(question, limit)
    for topic, other, reference in TOPICS:
        if topic.search(text) and not other.search(text):
            found.append(reference)
    return list(dict.fromkeys(found))[:limit]


def labels(article):
    """Formas em que o importador grava o rótulo, sem espaço: "Art.5º", "Art.121-A", "Art.1.829".
    Sem espaço porque algumas fontes escrevem "Art.1.992" grudado."""
    number, _, suffix = article.partition("-")
    suffix = f"-{suffix}" if suffix else ""
    forms = {number, f"{int(number):,}".replace(",", ".")}
    return sorted(f"Art.{form}{mark}{suffix}" for form in forms for mark in ("", "º", "°", "o"))


def article_of(label):
    """"Art. 1.829 (parte 2)" vira "1829"; rótulo que não é de artigo vira ""."""
    m = re.match(r"Art(?:\.|igo)\s*([\d.]*\d)[º°o]?((?:-[A-Z]+)?)", label or "")
    return m.group(1).replace(".", "") + m.group(2) if m else ""


def order_occurrences(rows, last):
    """Mantém juntas as partes de cada artigo e põe na frente a ocorrência pedida."""
    groups = []
    for row in rows:
        if "(parte " in row["label"] and groups:
            groups[-1].append(row)
        else:
            groups.append([row])
    return [row for group in (reversed(groups) if last else groups) for row in group]
