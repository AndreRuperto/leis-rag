"""Carga entre bancos. A parte com PostgreSQL usa um banco próprio, criado e apagado aqui."""
import gzip
import json
import os

import psycopg
import pytest
from psycopg.conninfo import make_conninfo

from app import ingest, transfer
from app.db import connection, init_db

VECTOR = "[" + ",".join(["1"] + ["0"] * 383) + "]"
needs_db = pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL"), reason="Requer TEST_DATABASE_URL")


def law(path, *passages, vector=VECTOR):
    return {**dict.fromkeys(transfer.LAW, "x"), "path": path,
            "passages": [[i, f"Art. {i}", text, vector] for i, text in enumerate(passages)]}


def write(target, laws, **changes):
    passages = [p for item in laws for p in item["passages"]]
    header = {"formato": 1, "leis": len(laws), "trechos": len(passages),
              "com_vetor": sum(p[3] is not None for p in passages), **changes}
    with gzip.open(target, "wt", encoding="utf-8") as out:
        out.writelines(json.dumps(item) + "\n" for item in (header, *laws))
    return str(target)


def test_file_that_does_not_match_header_is_refused(tmp_path):
    with pytest.raises(transfer.TransferError, match="não serve"):
        transfer.read(write(tmp_path / "a.gz", [law("a", "um")], trechos=2))
    (tmp_path / "b.gz").write_bytes(b"nada")
    with pytest.raises(transfer.TransferError, match="não serve"):
        transfer.read(tmp_path / "b.gz")


@pytest.fixture
def database(monkeypatch):
    base = os.environ["TEST_DATABASE_URL"]
    with psycopg.connect(base, autocommit=True) as admin:
        admin.execute("DROP DATABASE IF EXISTS leis_transfer_test")
        admin.execute("CREATE DATABASE leis_transfer_test")
    monkeypatch.setenv("DATABASE_URL", make_conninfo(base, dbname="leis_transfer_test"))
    monkeypatch.setenv("EMBEDDINGS_ENABLED", "0")
    yield
    with psycopg.connect(base, autocommit=True) as admin:
        admin.execute("DROP DATABASE leis_transfer_test")


def content():
    with connection() as conn:
        return conn.execute("""SELECT l.path, p.ordinal, p.content, p.embedding::text FROM laws l
                               JOIN passages p ON p.law_id = l.id ORDER BY 1, 2""").fetchall()


@needs_db
def test_load_backup_and_restore(database, tmp_path, capsys):
    old = write(tmp_path / "old.gz", [law("a", "antigo", vector=None), law("velha", "fica")])
    new = write(tmp_path / "new.gz", [law("a", "novo", "dois"), law("b", "três")])
    backup = str(tmp_path / "backup.gz")
    assert transfer.main(["importar", old, "--sim"]) == 0
    before = content()

    assert transfer.main(["importar", new]) == 0
    assert content() == before, "sem --sim nada muda"
    assert transfer.main(["importar", new, "--sim"]) == 1
    assert "--backup" in capsys.readouterr().err
    assert content() == before

    assert transfer.main(["importar", new, "--backup", backup, "--sim"]) == 0
    loaded = content()
    assert [row[:3] for row in loaded] == [("a", 0, "novo"), ("a", 1, "dois"), ("b", 0, "três"), ("velha", 0, "fica")]
    assert all(row[3] for row in loaded)
    assert transfer.main(["importar", new, "--backup", str(tmp_path / "outro.gz"), "--sim"]) == 0
    assert content() == loaded, "repetir a carga dá o mesmo banco"
    assert transfer.main(["importar", new, "--backup", backup, "--sim"]) == 1, "nunca sobrescreve uma cópia"

    assert transfer.main(["importar", backup, "--backup", str(tmp_path / "volta.gz"), "--remover-outras", "--sim"]) == 0
    assert content() == before


@needs_db
def test_failure_in_the_middle_changes_nothing(database, tmp_path):
    old = write(tmp_path / "old.gz", [law("a", "antigo")])
    assert transfer.main(["importar", old, "--sim"]) == 0
    before = content()
    broken = write(tmp_path / "broken.gz", [law("a", "novo"), law("b", "ruim", vector="[1,2]")])
    with pytest.raises(psycopg.Error):
        transfer.main(["importar", broken, "--backup", str(tmp_path / "backup.gz"), "--sim"])
    assert content() == before


@needs_db
def test_remote_server_needs_its_name(database, tmp_path, monkeypatch, capsys):
    source = write(tmp_path / "a.gz", [law("a", "um")])
    monkeypatch.setattr(transfer, "server", lambda: "banco.exemplo")
    assert transfer.main(["importar", source, "--sim"]) == 1
    assert "--servidor banco.exemplo" in capsys.readouterr().err
    assert transfer.main(["importar", source, "--sim", "--servidor", "banco.exemplo"]) == 0


@needs_db
def test_ingest_fills_missing_vectors_and_skips_model_when_nothing_changed(database, tmp_path, monkeypatch):
    source = tmp_path / "constituicao.md"
    source.write_text("# Lei\n\nArt. 1º Um.\n\nArt. 2º Dois.\n", encoding="utf-8")
    loads = []

    class Model:
        def encode(self, texts, **_):
            return [[1.0] + [0.0] * 383 for _ in texts]

    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setattr("sys.argv", ["ingest", "--path", str(source)])
    monkeypatch.setattr(ingest, "encoder",
                        lambda: loads.append(1) or (Model() if os.environ["EMBEDDINGS_ENABLED"] == "1" else None))
    ingest.main()
    assert all(row[3] is None for row in content())
    monkeypatch.setenv("EMBEDDINGS_ENABLED", "1")
    ingest.main()
    assert content() and all(row[3] for row in content())
    ingest.main()
    assert len(loads) == 2, "sem mudança, o modelo nem é carregado"


@needs_db
def test_collection_date_reaches_old_databases(database, tmp_path):
    """Banco criado antes da coluna: a cópia sai sem erro, a carga cria a coluna e a indexação preenche a data."""
    path = tmp_path / "dados" / "federal" / "a.md"
    path.parent.mkdir(parents=True)
    path.write_text("---\ntitulo: Lei A\nbaixado_em: 2026-10-13\n---\nArt. 1º Texto.\n", encoding="utf-8")
    root = tmp_path / "dados"

    def dates():
        with connection() as conn:
            return dict(conn.execute("SELECT path, collected_at FROM laws").fetchall())

    with connection() as conn:
        init_db(conn)
        ingest.index_file(conn, path, root)
        conn.execute("ALTER TABLE laws DROP COLUMN collected_at")
    backup = tmp_path / "antes.gz"
    item = law("b", "um")
    item["collected_at"] = "2026-10-20"
    assert transfer.main(["importar", write(tmp_path / "b.gz", [item]), "--backup", str(backup), "--sim"]) == 0
    assert transfer.read(backup)[1][0]["collected_at"] is None
    assert dates() == {"dados/federal/a.md": None, "b": "2026-10-20"}

    with connection() as conn:
        assert ingest.is_current(conn, path, root)
        ingest.sync_collection_date(conn, path, root)
    assert dates()["dados/federal/a.md"] == "2026-10-13"

    old_file = law("b", "um")
    del old_file["collected_at"]
    args = ["importar", write(tmp_path / "c.gz", [old_file]), "--backup", str(tmp_path / "d.gz"), "--sim"]
    assert transfer.main(args) == 0
    assert dates()["b"] is None
