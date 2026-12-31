"""Regrava os vetores com o contexto do trecho na frente (lei, capítulo e artigo). O texto e a busca por palavras não mudam.

Só para experimento: use numa cópia do banco local. A medição é a de sempre, com avaliacao.avaliar.
  EMBEDDINGS_ENABLED=1 DATABASE_URL=.../leis_ctx_nome python -m avaliacao.contexto nome
"""
import argparse
import json
import os
import re
import time
from concurrent.futures import ProcessPoolExecutor
from itertools import groupby

from app.db import connection
from app.ingest import encode_texts, encoder
from app.referencia import law_name

MODOS = ("nome", "capitulos")
_TITULO = re.compile(r"(?m)^(#{2,6})\s+(.+?)\s*$")
_modelo = None


def prefixos(linhas, modo):
    """linhas: (id, path, rótulo, texto), na ordem da lei. O título de um capítulo fica no fim do trecho anterior."""
    saida = {}
    for path, trechos in groupby(linhas, key=lambda x: x[1]):
        pilha = {}
        for id_, _, rotulo, texto in trechos:
            partes = [law_name(path)]
            if modo == "capitulos":
                partes += [pilha[n] for n in sorted(pilha)]
            partes.append(re.sub(r" \(parte \d+\)$", "", rotulo))
            saida[id_] = " > ".join(partes)
            for m in _TITULO.finditer(texto):
                nivel = len(m[1])
                pilha = {n: t for n, t in pilha.items() if n < nivel}
                pilha[nivel] = m[2]
    return saida


def _vetores(textos):
    global _modelo
    _modelo = _modelo or encoder()
    return encode_texts(_modelo, textos, "passage").tolist()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("modo", choices=MODOS)
    ap.add_argument("--so-mostrar", action="store_true", help="mostra exemplos de contexto e não grava")
    args = ap.parse_args()
    url = os.getenv("DATABASE_URL", "")
    if "127.0.0.1" not in url or "ctx" not in url.rsplit("/", 1)[-1]:
        ap.error('só grava em banco local com "ctx" no nome; confira DATABASE_URL')
    if os.getenv("EMBEDDINGS_ENABLED") != "1":
        ap.error("ligue EMBEDDINGS_ENABLED=1")
    inicio = time.time()
    with connection() as conn:
        linhas = conn.execute("""SELECT p.id, l.path, p.label, p.content FROM passages p JOIN laws l ON l.id = p.law_id
                                 ORDER BY l.path, p.ordinal""").fetchall()
        contexto = prefixos(linhas, args.modo)
        if args.so_mostrar:
            print("\n".join(contexto[x[0]] for x in linhas[:: len(linhas) // 15]))
            return
        textos = [f"{contexto[x[0]]}\n{x[3]}" for x in linhas]
        lotes = [textos[i:i + 100] for i in range(0, len(textos), 100)]
        with ProcessPoolExecutor(4) as pool:
            vetores = [v for lote in pool.map(_vetores, lotes) for v in lote]
        with conn.cursor() as cur:
            cur.executemany("UPDATE passages SET embedding = %s::vector WHERE id = %s",
                            [(json.dumps(v), x[0]) for v, x in zip(vetores, linhas)])
    print(json.dumps({"modo": args.modo, "trechos": len(linhas), "segundos": round(time.time() - inicio)}))


if __name__ == "__main__":
    main()
