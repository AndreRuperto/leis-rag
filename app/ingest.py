"""Importação incremental de normas Markdown para o banco de pesquisa.

Exemplos:
  python -m app.ingest
  python -m app.ingest --path dados/federal/leis-ordinarias --limit 500
  EMBEDDINGS_ENABLED=1 python -m app.ingest --path dados/constituicao.md
"""
import argparse
import hashlib
import os
import re
from datetime import date
from pathlib import Path

import yaml

from .db import connection, init_db
from .referencia import law_name

ARTICLE = re.compile(
    r"(?im)^\s*(?:\*\*)?\s*(Art(?:\.|igo|(?=\s))\s*l?\d+(?:\.\d{3})*[º°o]?(?:-[A-Z]+)?)"
)
HEADING = re.compile(r"(?m)^#{1,4}\s+.+$")
SECTION = re.compile(r"(?m)^(#{2,6})\s+(.+?)\s*$")
HEADER = re.compile(r"\A---\r?\n(.*?)\r?\n---\r?\n", re.DOTALL)
# O único limite de tamanho: o trecho guardado vai inteiro à tela e à IA.
MAX_PASSAGE = 5000
# Escolha medida em docs/measurements/README.md. Trocar de modelo exige reindexar com --force.
DEFAULT_EMBEDDING_MODEL = "intfloat/multilingual-e5-small"
SKIP_NAMES = {"README.md", "COBERTURA.md", "PROGRESSO.md"}


def split_long(label, text, max_size=MAX_PASSAGE):
    """Divide trechos muito longos preservando o artigo original no rótulo."""
    if len(text) <= max_size:
        return [(label, text)]
    paragraphs = re.split(r"\n\s*\n", text)
    parts = []
    current = ""
    for paragraph in paragraphs:
        if not paragraph.strip():
            continue
        # Fragmenta parágrafos longos, sem descartar qualquer texto.
        pieces = [paragraph[i:i + max_size] for i in range(0, len(paragraph), max_size)]
        for piece in pieces:
            if current and len(current) + len(piece) + 2 > max_size:
                parts.append(current.strip())
                current = ""
            current += ("\n\n" if current else "") + piece
    if current:
        parts.append(current.strip())
    return [
        (label if i == 0 else f"{label} (parte {i + 1})", part)
        for i, part in enumerate(parts)
    ]


def article_label(text):
    """Rótulo na forma que a busca por número procura. A fonte às vezes escreve "Art 1.636" e "Art. l97" (letra l)."""
    return re.sub(r"(?i)^Art\s", "Art. ", re.sub(r"(?i)^(Art(?:\.|igo)?\s*)l(?=\d)", r"\g<1>1", text))


def split_passages(body):
    """Tenta separar por artigo; recorre a títulos Markdown ou texto corrido."""
    matches = list(ARTICLE.finditer(body))
    if not matches:
        matches = list(HEADING.finditer(body))
    if not matches:
        return split_long("Texto", body.strip()) if body.strip() else []

    passages = []
    intro = body[:matches[0].start()].strip()
    if intro:
        passages.extend(split_long("Introdução", intro))
    for i, match in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(body)
        text = body[match.start():end].strip()
        label = article_label(match.group(1)) if match.re is ARTICLE else match.group(0).lstrip("# ").strip()
        passages.extend(split_long(label, text))
    return passages


def collection_date(metadata, body):
    """Dia em que o texto foi baixado da fonte. Data ausente ou inválida vira vazio: o site não mostra palpite."""
    found = re.search(r"(?m)^> Fonte: .*?\bobtido em (\d{4}-\d{2}-\d{2})", body)
    value = str(metadata.get("baixado_em") or (found.group(1) if found else ""))
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        return ""


def parse_document(content, relative_path):
    """Suporta YAML do acervo e a Constituição, que não tem frontmatter."""
    header = HEADER.match(content)
    metadata = yaml.safe_load(header.group(1)) if header else {}
    metadata = metadata if isinstance(metadata, dict) else {}
    body = content[header.end():] if header else content

    path_parts = Path(relative_path).parts
    root = path_parts[0] if path_parts else ""
    sphere = {
        "federal": "federal",
        "estaduais": "estadual",
        "municipais": "municipal",
        "reguladores": "regulador",
        "jurisprudencia": "jurisprudencia",
        "tratados": "tratado",
    }.get(root, "federal")
    uf = metadata.get("uf")
    if not uf and root in ("estaduais", "municipais") and len(path_parts) > 1:
        uf = path_parts[1]

    title_match = re.search(r"(?m)^#\s+(.+)$", body)
    title = str(metadata.get("titulo") or (
        title_match.group(1).strip() if title_match else Path(relative_path).stem
    ))
    source = str(metadata.get("fonte") or "")
    if not source and Path(relative_path).name == "constituicao.md":
        found = re.search(r"\[texto compilado do Planalto\]\((https?://[^)]+)\)", body)
        if found:
            source = found.group(1)
    return {
        "title": title,
        "sphere": sphere,
        "uf": str(uf) if uf else None,
        "law_type": str(metadata.get("tipo") or (
            "Constituição Federal" if Path(relative_path).name == "constituicao.md" else ""
        )),
        "number": str(metadata.get("numero") or ""),
        "law_date": str(metadata.get("data") or ""),
        "status": str(metadata.get("situacao") or ""),
        "text_version": str(metadata.get("versao_texto") or ""),
        "source_url": source,
        "collected_at": collection_date(metadata, body),
        "passages": split_passages(body),
    }


def embedding_model_name():
    return os.getenv("EMBEDDING_MODEL") or DEFAULT_EMBEDDING_MODEL


def encoder():
    if os.getenv("EMBEDDINGS_ENABLED", "0") != "1":
        return None
    name = embedding_model_name()
    try:
        if name == DEFAULT_EMBEDDING_MODEL:
            from .onnx_encoder import OnnxE5
            return OnnxE5()
        from sentence_transformers import SentenceTransformer
    except ImportError as exc:
        needed = ("app/requirements-embeddings.txt" if name == DEFAULT_EMBEDDING_MODEL
                  else "avaliacao/requirements.txt")
        raise RuntimeError(f"Para ativar embeddings com {name}, instale {needed}") from exc
    return SentenceTransformer(name)


def encode_texts(model, texts, kind):
    """Gera vetores. A família E5 foi treinada com os prefixos "query: " e "passage: "."""
    if "e5" in embedding_model_name().lower():
        texts = [f"{kind}: {text}" for text in texts]
    return model.encode(texts, show_progress_bar=False, normalize_embeddings=True)


def embedding_texts(path, title, passages):
    """Texto que vira vetor: lei, título, capítulo, seção e artigo na frente do trecho. Medido em docs/measurements/README.md.

    passages: [(rótulo, texto)] da lei inteira, na ordem. O título de um capítulo fica no fim do trecho anterior a ele."""
    texts, sections = [], {}
    for label, content in passages:
        parts = [law_name(path) or title, *(sections[level] for level in sorted(sections)),
                 re.sub(r" \(parte \d+\)$", "", label)]
        texts.append(" > ".join(parts) + "\n" + content)
        for found in SECTION.finditer(content):
            level = len(found[1])
            sections = {k: v for k, v in sections.items() if k < level} | {level: found[2]}
    return texts


def is_current(conn, path, data_root):
    """Diz se o arquivo já está no banco. Com os vetores ligados, lei sem vetor conta como desatualizada:
    ela ficaria fora da busca por significado e sumiria dos resultados sem erro."""
    db_path = f"dados/{path.resolve().relative_to(data_root.resolve()).as_posix()}"
    checksum = hashlib.sha256(path.read_text(encoding="utf-8-sig").encode("utf-8")).hexdigest()
    row = conn.execute("""SELECT l.checksum, EXISTS (SELECT 1 FROM passages p
                              WHERE p.law_id = l.id AND p.embedding IS NULL)
                          FROM laws l WHERE l.path = %s""", (db_path,)).fetchone()
    return bool(row) and row[0] == checksum and not (row[1] and os.getenv("EMBEDDINGS_ENABLED", "0") == "1")


def sync_collection_date(conn, path, data_root):
    """Preenche a data de lei que já estava no banco antes de a coluna existir, sem reindexar."""
    relative = path.resolve().relative_to(data_root.resolve()).as_posix()
    collected = parse_document(path.read_text(encoding="utf-8-sig"), relative)["collected_at"]
    conn.execute("""UPDATE laws SET collected_at = %s
                    WHERE path = %s AND collected_at IS DISTINCT FROM %s""", (collected, f"dados/{relative}", collected))


def index_file(conn, path, data_root, model=None, force=False):
    relative = path.resolve().relative_to(data_root.resolve()).as_posix()
    raw = path.read_text(encoding="utf-8-sig")
    checksum = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    db_path = f"dados/{relative}"
    row = conn.execute("SELECT checksum FROM laws WHERE path = %s", (db_path,)).fetchone()
    if row and row[0] == checksum and not force:
        return "unchanged", 0

    parsed = parse_document(raw, relative)
    if not parsed["passages"]:
        # Sem trechos, o texto antigo não pode continuar aparecendo na busca (os trechos saem junto com a lei).
        conn.execute("DELETE FROM laws WHERE path = %s", (db_path,))
        return "empty", 0

    law_id = conn.execute("""
        INSERT INTO laws (
            path, title, sphere, uf, law_type, number, law_date,
            status, text_version, source_url, checksum, collected_at
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (path) DO UPDATE SET
            title = EXCLUDED.title, sphere = EXCLUDED.sphere,
            uf = EXCLUDED.uf, law_type = EXCLUDED.law_type,
            number = EXCLUDED.number, law_date = EXCLUDED.law_date,
            status = EXCLUDED.status, text_version = EXCLUDED.text_version,
            source_url = EXCLUDED.source_url, checksum = EXCLUDED.checksum,
            collected_at = EXCLUDED.collected_at, indexed_at = now()
        RETURNING id
    """, (
        db_path, parsed["title"], parsed["sphere"], parsed["uf"],
        parsed["law_type"], parsed["number"], parsed["law_date"],
        parsed["status"], parsed["text_version"], parsed["source_url"],
        checksum, parsed["collected_at"],
    )).fetchone()[0]
    conn.execute("DELETE FROM passages WHERE law_id = %s", (law_id,))

    passages = parsed["passages"]
    embeddings = encode_texts(model, embedding_texts(db_path, parsed["title"], passages), "passage") if model else None
    rows = []
    for i, (label, content) in enumerate(passages):
        vector = None
        if embeddings is not None:
            vector = "[" + ",".join(f"{float(x):.8f}" for x in embeddings[i]) + "]"
        rows.append((law_id, i, label, content, vector))
    with conn.cursor() as cur:
        cur.executemany("""
            INSERT INTO passages (law_id, ordinal, label, content, embedding)
            VALUES (%s, %s, %s, %s, %s::vector)
        """, rows)
    return "indexed", len(rows)


def eligible_files(target):
    if target.is_file():
        yield target
    else:
        for path in target.rglob("*.md"):
            if path.name not in SKIP_NAMES and "scripts" not in path.parts:
                yield path


def main():
    parser = argparse.ArgumentParser(description="Indexa legislação Markdown em PostgreSQL")
    parser.add_argument("--path", default="dados/constituicao.md",
                        help="Arquivo ou diretório dentro de dados/")
    parser.add_argument("--limit", type=int, default=50,
                        help="Máximo de arquivos indexados por execução, sem contar os que já estão em dia (padrão: 50)")
    parser.add_argument("--force", action="store_true",
                        help="Reindexar mesmo quando o SHA-256 não mudou")
    args = parser.parse_args()

    data_root = Path(os.getenv("DATA_DIR", "dados")).resolve()
    target = Path(args.path).resolve()
    if not target.is_relative_to(data_root) or not target.exists():
        parser.error("--path deve existir dentro de dados/")
    if args.limit < 1:
        parser.error("--limit deve ser maior que zero")

    model, loaded = None, False
    totals = {"indexed": 0, "unchanged": 0, "empty": 0, "passages": 0}
    with connection() as conn:
        init_db(conn)
        conn.commit()
        for path in eligible_files(target):
            if totals["indexed"] >= args.limit:   # o que já está em dia não gasta o limite
                break
            try:
                if not args.force and is_current(conn, path, data_root):
                    result, count = "unchanged", 0
                    sync_collection_date(conn, path, data_root)
                else:
                    if not loaded:   # só carrega o modelo se houver o que indexar
                        model, loaded = encoder(), True
                    result, count = index_file(conn, path, data_root, model, force=True)
                conn.commit()
                totals[result] += 1
                totals["passages"] += count
                print(f"{result:9s} {path} ({count} trechos)")
            except Exception:
                conn.rollback()
                raise
    print("Resumo:", totals)


if __name__ == "__main__":
    main()
