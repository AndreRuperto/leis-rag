"""Indexa as leis da avaliação (avaliacao/leis.json) no banco de DATABASE_URL. Pode rodar de novo: pula o que não mudou.

  python -m avaliacao.indexar            # EMBEDDINGS_ENABLED=1 grava também os vetores
  python -m avaliacao.indexar --force    # refaz tudo
"""
import argparse
import json
import os
import time
from pathlib import Path

from app.db import connection, init_db
from app.ingest import encoder, index_file

from .gabarito import LEIS, RAIZ


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--force", action="store_true", help="reindexa mesmo sem mudança no texto")
    ap.add_argument("--json", action="store_true", help="resumo em JSON")
    args = ap.parse_args()
    if not any(h in os.getenv("DATABASE_URL", "localhost") for h in ("localhost", "127.0.0.1")):
        ap.error("este script só grava em banco local; confira DATABASE_URL")
    inicio, modelo, resumo = time.time(), encoder(), {}
    with connection() as conn:
        init_db(conn)
        for sigla, path in LEIS.items():
            estado, trechos = index_file(conn, Path(RAIZ / path), RAIZ / "dados", modelo, args.force)
            conn.commit()
            resumo[sigla] = {"estado": estado, "trechos": trechos}
    saida = {"leis": resumo, "segundos": round(time.time() - inicio, 1)}
    print(json.dumps(saida, ensure_ascii=False) if args.json else
          "\n".join(f"{s:6} {r['estado']:9} {r['trechos']} trechos" for s, r in resumo.items())
          + f"\n{saida['segundos']} s")


if __name__ == "__main__":
    main()
