"""Experimento: quanto a busca por palavras deve pesar na fusão com os vetores. Não muda o app.

Usa o modelo de EMBEDDING_MODEL, que tem de ser o mesmo da indexação.
  python -m avaliacao.pesos --gravar docs/measurements/pesos.json
"""
import argparse
import json
import os
from pathlib import Path

import app.search as busca
from app.db import connection
from app.ingest import encode_texts, encoder

from .avaliar import grupos
from .gabarito import normal, perguntas

PESOS = (0, 0.1, 0.25, 0.5, 1)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--gravar", type=Path, help="grava o JSON neste arquivo")
    ap.add_argument("--perguntas", default="perguntas.txt", help="arquivo de perguntas em avaliacao/")
    args = ap.parse_args()
    modelo = encoder()
    if modelo is None:
        ap.error("ligue os vetores com EMBEDDINGS_ENABLED=1")
    busca.embedding_model = lambda: None   # aqui search() devolve só o ranking por palavras
    posicoes = {p: [] for p in PESOS}
    with connection() as conn:
        for p in perguntas(args.perguntas):
            certos = set()
            for a in p["aceitos"]:
                for numero, texto, ids in grupos(conn, a["path"]):
                    if numero == a["artigo"] and normal(a["trecho"]) in texto:
                        certos |= ids
            vetor = "[" + ",".join(f"{x:.8f}" for x in encode_texts(modelo, [p["pergunta"]], "query")[0]) + "]"
            por_vetor = [r[0] for r in conn.execute(
                "SELECT id FROM passages ORDER BY embedding <=> %s::vector LIMIT 50", (vetor,))]
            por_palavra = [r["id"] for r in busca.search(p["pergunta"], limit=50)]
            for peso in PESOS:
                nota = {}
                for ranking, w in ((por_vetor, 1), (por_palavra, peso)):
                    for i, trecho in enumerate(ranking, 1):
                        nota[trecho] = nota.get(trecho, 0) + w / (60 + i)
                topo = sorted(nota, key=nota.get, reverse=True)[:10]
                posicoes[peso].append(next((i for i, t in enumerate(topo, 1) if t in certos), None))
    n = len(posicoes[1])
    r = {"modelo": os.getenv("EMBEDDING_MODEL", "padrão"), "arquivo": args.perguntas, "perguntas": n, "pesos": {
        str(p): {**{f"recall@{k}": round(sum((x or 99) <= k for x in v) / n, 3) for k in (1, 3, 5, 8, 10)},
                 "mrr@10": round(sum(1 / x for x in v if x) / n, 3)} for p, v in posicoes.items()}}
    texto = json.dumps(r, ensure_ascii=False, indent=1)
    if args.gravar:
        args.gravar.write_text(texto + "\n", encoding="utf-8")
    print(texto)


if __name__ == "__main__":
    main()
