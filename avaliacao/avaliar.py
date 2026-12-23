"""Mede a busca com as perguntas do gabarito: acerto no topo k (recall@k) e MRR@10.

Usa a mesma função app.search.search da API. Acerto = algum trecho do artigo certo entre os k primeiros.
Pergunta cuja lei não está no índice conta como erro e aparece em "cobertura".

  python -m avaliacao.avaliar --nome base --json
  python -m avaliacao.avaliar --nome base --gravar docs/measurements/base.json
"""
import argparse
import json
import os
import re
import statistics
import sys
import time
from datetime import datetime, timezone
from itertools import groupby
from pathlib import Path

from app.db import connection
from app.ingest import embedding_model_name
from app.search import search, semantic_status

from .gabarito import _ART, conferir, normal, perguntas

KS = (1, 3, 5, 8, 10)


def grupos(conn, path):
    """Junta as partes de um mesmo artigo: [(número, texto inteiro, {ids})]."""
    linhas = conn.execute("""SELECT p.id, p.label, p.content FROM passages p JOIN laws l ON l.id = p.law_id
                             WHERE l.path = %s ORDER BY p.ordinal""", (path,)).fetchall()
    inicio, marcados = 0, []
    for linha in linhas:
        inicio += not re.search(r" \(parte \d+\)$", linha[1])
        marcados.append((inicio, linha))
    saida = []
    for _, bloco in groupby(marcados, key=lambda x: x[0]):
        bloco = [x[1] for x in bloco]
        numero = _ART.match(bloco[0][2])
        saida.append((numero and numero[1] + (numero[2] or ""), normal(" ".join(b[2] for b in bloco)),
                      {b[0] for b in bloco}))
    return saida


def avaliar(nome, arquivo="perguntas.txt"):
    with connection() as conn:
        leis, trechos, vetores = conn.execute(
            "SELECT (SELECT count(*) FROM laws), count(*), count(embedding) FROM passages").fetchone()
        cache, itens = {}, []
        for p in perguntas(arquivo):
            ids = set()
            for a in p["aceitos"]:
                if a["path"] not in cache:
                    cache[a["path"]] = grupos(conn, a["path"])
                for numero, texto, do_artigo in cache[a["path"]]:
                    if numero == a["artigo"] and normal(a["trecho"]) in texto:
                        ids |= do_artigo
            itens.append({"pergunta": p["pergunta"], "ids": ids,
                          "gabarito": [f'{a["lei"]} {a["artigo"]}' for a in p["aceitos"]]})
    search("aquecimento da busca", limit=10)   # carrega o modelo fora da medição de tempo
    if semantic_status() == "failed":
        sys.exit("O modelo de vetores falhou e a busca caiu para palavras: a medição não valeria. Veja o log acima.")
    tempos = []
    for item in itens:
        t = time.perf_counter()
        achados = search(item["pergunta"], limit=10)
        tempos.append((time.perf_counter() - t) * 1000)
        ids = item.pop("ids")
        item["no_indice"] = bool(ids)
        item["posicao"] = next((i for i, r in enumerate(achados, 1) if r["id"] in ids), None)
        item["primeiro"] = f'{achados[0]["title"]} · {achados[0]["article"]}' if achados else None

    def resumo(lista):
        n = len(lista)
        return {"perguntas": n,
                **{f"recall@{k}": round(sum((i["posicao"] or 99) <= k for i in lista) / n, 3) for k in KS},
                "mrr@10": round(sum(1 / i["posicao"] for i in lista if i["posicao"]) / n, 3)} if n else None
    return {
        "nome": nome, "arquivo": arquivo, "quando": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "indice": {"leis": leis, "trechos": trechos, "com_vetor": vetores},
        "modelo": embedding_model_name() if os.getenv("EMBEDDINGS_ENABLED") == "1" else None,
        "geral": resumo(itens), "so_no_indice": resumo([i for i in itens if i["no_indice"]]),
        "tempo_ms": {"p50": round(statistics.median(tempos)), "max": round(max(tempos))},
        "itens": itens,
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--nome", default="medicao", help="nome desta configuração")
    ap.add_argument("--json", action="store_true", help="imprime o resultado inteiro em JSON")
    ap.add_argument("--gravar", type=Path, help="grava o JSON neste arquivo")
    ap.add_argument("--perguntas", default="perguntas.txt", help="arquivo de perguntas em avaliacao/")
    args = ap.parse_args()
    if erros := conferir(args.perguntas):
        sys.exit("Gabarito não bate com o texto da lei:\n" + "\n".join(erros))
    r = avaliar(args.nome, args.perguntas)
    texto = json.dumps(r, ensure_ascii=False, indent=1)
    if args.gravar:
        args.gravar.parent.mkdir(parents=True, exist_ok=True)
        args.gravar.write_text(texto + "\n", encoding="utf-8")
    if args.json:
        print(texto)
    else:
        print(r["nome"], r["indice"], "p50", r["tempo_ms"]["p50"], "ms")
        print("  geral       ", r["geral"])
        print("  só no índice", r["so_no_indice"])


if __name__ == "__main__":
    main()
