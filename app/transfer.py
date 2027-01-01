"""Leva leis já indexadas, com os vetores, de um banco para outro. O banco usado é o de DATABASE_URL.

  python -m app.transfer status --json
  python -m app.transfer exportar leis.jsonl.gz
  python -m app.transfer importar leis.jsonl.gz                               # só simula
  python -m app.transfer importar leis.jsonl.gz --backup antes.jsonl.gz --sim # grava
  python -m app.transfer importar antes.jsonl.gz --backup depois.jsonl.gz --remover-outras --sim   # volta atrás

Tudo entra numa transação só: ou o banco fica igual ao arquivo, ou nada muda. Banco fora deste computador
pede também --servidor com o nome dele. Uso previsto e ensaio em PROXIMOS_PASSOS.md.
"""
import argparse
import gzip
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from psycopg.conninfo import conninfo_to_dict
from psycopg.rows import dict_row

from .db import DEFAULT_DATABASE_URL, connection, init_db
from .ingest import embedding_model_name, embedding_texts, encode_texts, encoder

LAW = ("path", "title", "sphere", "uf", "law_type", "number", "law_date", "status", "text_version", "source_url",
       "checksum", "collected_at")
LOCAL = {"", "localhost", "127.0.0.1", "::1"}
MIN_SIMILARITY = 0.999


class TransferError(Exception):
    """Erro esperado, com mensagem que diz o que fazer."""


def server():
    return conninfo_to_dict(os.getenv("DATABASE_URL", DEFAULT_DATABASE_URL)).get("host") or ""


def counts(conn):
    if conn.execute("SELECT to_regclass('passages')").fetchone()[0] is None:
        return {"leis": 0, "trechos": 0, "com_vetor": 0, "leis_sem_vetor": []}
    laws, passages, vectors = conn.execute(
        "SELECT (SELECT count(*) FROM laws), count(*), count(embedding) FROM passages").fetchone()
    missing = conn.execute("""SELECT l.path FROM laws l JOIN passages p ON p.law_id = l.id
                              WHERE p.embedding IS NULL GROUP BY l.path ORDER BY l.path""").fetchall()
    return {"leis": laws, "trechos": passages, "com_vetor": vectors, "leis_sem_vetor": [row[0] for row in missing]}


def check_model(conn):
    """Recalcula cinco trechos: pega vetor de outro modelo, ou sem o contexto na frente, antes de ele chegar ao site."""
    model = encoder()
    if model is None:
        raise TransferError("Ligue EMBEDDINGS_ENABLED=1 para conferir os vetores, ou use --sem-conferir-modelo.")
    import numpy as np
    rows = conn.execute("""SELECT law_id, ordinal, embedding::text FROM (
            SELECT *, row_number() OVER (ORDER BY id) - 1 AS n, count(*) OVER () AS total
            FROM passages WHERE embedding IS NOT NULL) t
        WHERE n IN (0, total / 4, total / 2, total * 3 / 4, total - 1)""").fetchall()
    texts = []
    for law_id, ordinal, _ in rows:
        path, title = conn.execute("SELECT path, title FROM laws WHERE id = %s", (law_id,)).fetchone()
        # O contexto do trecho vem dos anteriores da mesma lei.
        passages = conn.execute("SELECT label, content FROM passages WHERE law_id = %s AND ordinal <= %s ORDER BY ordinal",
                                (law_id, ordinal)).fetchall()
        texts.append(embedding_texts(path, title, passages)[-1])
    fresh = encode_texts(model, texts, "passage")
    worst = min(float(np.dot(vector, json.loads(row[2]))) for vector, row in zip(fresh, rows))
    if worst < MIN_SIMILARITY:
        raise TransferError(f"Os vetores do banco não são do modelo ou do contexto atual (semelhança {worst:.4f}). "
                            "Reindexe com --force antes de exportar.")
    return round(worst, 6)


def export(conn, target):
    """Grava num arquivo temporário e só troca o nome no fim, para nunca sobrar arquivo pela metade."""
    if target.exists():
        raise TransferError(f"{target} já existe. Escolha outro nome ou apague o arquivo.")
    header = {"formato": 1, "criado": datetime.now(timezone.utc).isoformat(timespec="seconds"), **counts(conn)}
    header["modelo"] = embedding_model_name() if header["com_vetor"] else None
    partial = target.with_name(target.name + ".parcial")
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        with gzip.open(partial, "wt", encoding="utf-8") as out:
            out.write(json.dumps(header, ensure_ascii=False) + "\n")
            # Banco ou arquivo de antes da coluna collected_at: a data vai vazia, em vez de dar erro.
            found = {row[0] for row in conn.execute("""SELECT attname FROM pg_attribute
                                                       WHERE attrelid = to_regclass('laws') AND attnum > 0""")}
            columns = ", ".join(c if c in found else f"NULL AS {c}" for c in LAW)
            laws = [] if not header["leis"] else conn.cursor(row_factory=dict_row).execute(
                f"SELECT id, {columns} FROM laws ORDER BY id").fetchall()
            for law in laws:
                law["passages"] = conn.execute("""SELECT ordinal, label, content, embedding::text FROM passages
                                                  WHERE law_id = %s ORDER BY ordinal""", (law.pop("id"),)).fetchall()
                out.write(json.dumps(law, ensure_ascii=False) + "\n")
        read(partial)
        partial.replace(target)
    finally:
        partial.unlink(missing_ok=True)
    return header


def read(source):
    """Lê o arquivo inteiro e confere com o cabeçalho antes de qualquer escrita."""
    try:
        with gzip.open(source, "rt", encoding="utf-8") as lines:
            header = json.loads(next(lines))
            laws = [json.loads(line) for line in lines]
        if header["formato"] != 1:
            raise ValueError("formato desconhecido")
        found = (len(laws), sum(len(law["passages"]) for law in laws),
                 sum(p[3] is not None for law in laws for p in law["passages"]))
        expected = (header["leis"], header["trechos"], header["com_vetor"])
        if found != expected:
            raise ValueError(f"esperava {expected} leis, trechos e vetores, achei {found}")
    except (OSError, EOFError, StopIteration, ValueError, KeyError, TypeError) as exc:
        raise TransferError(f"{source} não serve para importar: {exc or 'arquivo vazio'}") from exc
    return header, laws


def plan(conn, laws, remove_others):
    current = {}
    if counts(conn)["leis"]:
        current = dict(conn.execute("SELECT path, checksum FROM laws").fetchall())
    paths = {law["path"] for law in laws}
    others = sorted(set(current) - paths)
    return {"novas": sorted(paths - set(current)), "recarregadas": sorted(paths & set(current)),
            "removidas": others if remove_others else [], "mantidas": [] if remove_others else others}


def load(conn, header, laws, remove_others=False):
    """Escreve sem confirmar a transação. Quem chama confirma só depois desta conferência passar."""
    init_db(conn)
    paths = [law["path"] for law in laws]
    if remove_others:
        conn.execute("DELETE FROM laws WHERE path <> ALL(%s)", (paths,))
    columns = LAW[1:]
    for law in laws:
        law_id = conn.execute(f"""
            INSERT INTO laws ({', '.join(LAW)}) VALUES ({', '.join(['%s'] * len(LAW))})
            ON CONFLICT (path) DO UPDATE SET {', '.join(f'{c} = EXCLUDED.{c}' for c in columns)}, indexed_at = now()
            RETURNING id""", [law.get(c) for c in LAW]).fetchone()[0]
        conn.execute("DELETE FROM passages WHERE law_id = %s", (law_id,))
        with conn.cursor() as cur:
            cur.executemany("""INSERT INTO passages (law_id, ordinal, label, content, embedding)
                               VALUES (%s, %s, %s, %s, %s::vector)""", [(law_id, *p) for p in law["passages"]])
    found = conn.execute("""SELECT count(DISTINCT l.id), count(p.id), count(p.embedding) FROM laws l
                            LEFT JOIN passages p ON p.law_id = l.id WHERE l.path = ANY(%s)""", (paths,)).fetchone()
    expected = (header["leis"], header["trechos"], header["com_vetor"])
    if found != expected:
        raise TransferError(f"Conferência falhou: esperava {expected}, o banco ficou com {found}. Nada foi gravado.")


def run(args):
    host = server()
    if args.command == "status":
        with connection() as conn:
            return {"servidor": host or "local", **counts(conn)}
    if args.command == "exportar":
        with connection() as conn:
            total = counts(conn)
            if not total["leis"]:
                raise TransferError("O banco está vazio: não há o que exportar.")
            similarity = check_model(conn) if total["com_vetor"] and not args.sem_conferir_modelo else None
            return {"servidor": host or "local", "arquivo": str(args.arquivo), "semelhanca_minima": similarity,
                    **export(conn, args.arquivo)}

    header, laws = read(args.arquivo)
    with connection() as conn:
        before = counts(conn)
        result = {"servidor": host or "local", "arquivo": header, "antes": before,
                  "plano": plan(conn, laws, args.remover_outras), "gravado": False}
        if not args.sim:
            return result
        if host not in LOCAL and args.servidor != host:
            raise TransferError(f"O banco fica em outro servidor. Para gravar nele, acrescente --servidor {host}")
        if before["leis"]:
            if not args.backup:
                raise TransferError("O banco já tem leis. Diga onde guardar a cópia com --backup ARQUIVO.")
            export(conn, args.backup)
            result["backup"] = str(args.backup)
        load(conn, header, laws, args.remover_outras)
        result["depois"] = counts(conn)
    result["gravado"] = True
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    status = commands.add_parser("status", help="conta leis, trechos e vetores do banco")
    out = commands.add_parser("exportar", help="grava as leis do banco num arquivo")
    out.add_argument("arquivo", type=Path)
    out.add_argument("--sem-conferir-modelo", action="store_true", help="não recalcula a amostra de vetores")
    into = commands.add_parser("importar", help="põe as leis do arquivo no banco; sem --sim, só simula")
    into.add_argument("arquivo", type=Path)
    into.add_argument("--backup", type=Path, help="arquivo novo com a cópia do banco antes da carga")
    into.add_argument("--remover-outras", action="store_true", help="apaga do banco as leis que não estão no arquivo")
    into.add_argument("--servidor", help="nome do servidor remoto, para confirmar a gravação fora deste computador")
    into.add_argument("--sim", action="store_true", help="grava de verdade")
    for command in (status, out, into):
        command.add_argument("--json", action="store_true", help="resultado em JSON")
    args = parser.parse_args(argv)
    try:
        result = run(args)
    except TransferError as exc:
        print(f"erro: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False) if args.json else
          "\n".join(f"{key}: {value}" for key, value in result.items()))
    if args.command == "importar" and not args.sim:
        print("Simulação: nada foi gravado. Para gravar, acrescente --sim.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
