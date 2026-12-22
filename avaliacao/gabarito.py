"""Lê as perguntas e confere se o trecho do gabarito existe no artigo indicado, no texto da lei."""
import json
import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
LEIS = json.loads((RAIZ / "avaliacao/leis.json").read_text(encoding="utf-8"))
_ART = re.compile(r"(?im)^\s*(?:\*\*)?\s*Art(?:\.|igo)\s*(\d+(?:\.\d{3})*)[º°o]?(-[A-Z]+)?")
_ITEM = re.compile(r'^(\w+) (\S+) "(.+)"$')


def normal(texto):
    return re.sub(r"\s+", " ", texto.replace("*", "")).lower()


def perguntas():
    saida = []
    for linha in (RAIZ / "avaliacao/perguntas.txt").read_text(encoding="utf-8").splitlines():
        if not linha.strip() or linha.startswith("#"):
            continue
        pergunta, aceitos = (p.strip() for p in linha.split("|"))
        itens = []
        for item in aceitos.split(" ; "):
            lei, artigo, trecho = _ITEM.match(item.strip()).groups()
            itens.append({"lei": lei, "path": LEIS[lei], "artigo": artigo, "trecho": trecho})
        saida.append({"pergunta": pergunta, "aceitos": itens})
    return saida


def artigos(path):
    """[(número, texto)] direto do arquivo, sem passar pelo importador que está sendo avaliado."""
    corpo = (RAIZ / path).read_text(encoding="utf-8-sig")
    achados = list(_ART.finditer(corpo))
    return [(m[1] + (m[2] or ""), corpo[m.start():(achados[i + 1].start() if i + 1 < len(achados) else len(corpo))])
            for i, m in enumerate(achados)]


def conferir():
    cache, erros = {}, []
    for p in perguntas():
        for a in p["aceitos"]:
            arts = cache.setdefault(a["path"], artigos(a["path"]))
            if not any(n == a["artigo"] and normal(a["trecho"]) in normal(t) for n, t in arts):
                onde = [n for n, t in arts if normal(a["trecho"]) in normal(t)][:6]
                erros.append(f'{p["pergunta"]} | {a["lei"]} {a["artigo"]} "{a["trecho"]}" (está em: {onde})')
    return erros


if __name__ == "__main__":
    falhas = conferir()
    print("\n".join(falhas) or f"{len(perguntas())} perguntas com gabarito conferido no texto da lei")
    raise SystemExit(bool(falhas))
