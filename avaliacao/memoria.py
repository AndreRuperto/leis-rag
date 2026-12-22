"""Mede memória, tempo e qualidade da busca em contêiner Linux, com e sem vetores. Só usa o banco local da avaliação.

Precisa do contêiner leis-rag-aval ligado e indexado com o E5 (docs/measurements/README.md).
  python -m avaliacao.memoria --gravar docs/measurements/memoria.json
"""
import argparse
import json
import re
import statistics
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

from .gabarito import RAIZ, perguntas

BANCO, CACHE, ARQUIVOS = "leis-rag-aval", "leis-rag-hf", ("perguntas.txt", "perguntas-confirmacao.txt")
VARIANTES = {   # nome: (imagem, ambiente)
    "sem vetores": ("base", {}),
    "PyTorch (CPU)": ("torch", {"EMBEDDINGS_ENABLED": "1"}),
    "ONNX fp32": ("onnx", {"EMBEDDINGS_ENABLED": "1", "ONNX_ARQUIVO": "onnx/model.onnx"}),
    "ONNX int8": ("onnx", {"EMBEDDINGS_ENABLED": "1", "ONNX_ARQUIVO": "onnx/model_qint8_avx512_vnni.onnx"}),
}
SERVIDOR = ("import avaliacao.onnx_modelo as o, uvicorn; o.ligar(); "
            "uvicorn.run('app.main:app', host='127.0.0.1', port=8000, log_level='warning')")
CLIENTE = """
import json, sys, time, urllib.parse, urllib.request
t = []
for q in json.load(sys.stdin):
    i = time.perf_counter()
    urllib.request.urlopen('http://127.0.0.1:8000/api/search?' + urllib.parse.urlencode({'q': q}), timeout=180).read()
    t.append((time.perf_counter() - i) * 1000)
print(json.dumps(t))
"""
QUALIDADE = """
import json, sys
import avaliacao.onnx_modelo as o
o.ligar()
from avaliacao.avaliar import avaliar
print(json.dumps({a: {k: avaliar('x', a)['geral'][k] for k in ('recall@5', 'recall@10', 'mrr@10')} for a in sys.argv[1:]}))
"""


def docker(*args, entrada=None):
    r = subprocess.run(["docker", *args], input=entrada, capture_output=True, text=True, encoding="utf-8")
    if r.returncode:
        raise SystemExit(f"docker {' '.join(args)[:200]}\n{r.stderr[-2000:]}")
    return (r.stdout + (r.stderr if args[0] == "logs" else "")).strip()


def memoria(nome):
    """MB do processo do servidor: anon é dele, arquivo é código e modelo mapeados do disco."""
    s = docker("exec", nome, "cat", "/proc/1/status")
    mb = lambda c: round(int(re.search(rf"{c}:\s+(\d+)", s)[1]) / 1024)
    return {"anon_mb": mb("RssAnon"), "arquivo_mb": mb("RssFile"), "pico_mb": mb("VmHWM")}


def medir(imagem, ambiente, cpus):
    nome = "leis-rag-memoria"
    subprocess.run(["docker", "rm", "-f", nome], capture_output=True)
    env = {"DATABASE_URL": "postgresql://leis:leis_local@127.0.0.1:5432/leis", "DATA_DIR": "/srv/dados",
           "HF_HOME": "/hf", "OMP_NUM_THREADS": str(cpus), **ambiente}
    montar = [x for p in ("app", "avaliacao", "dados") for x in ("-v", f"{RAIZ / p}:/srv/{p}:ro")]
    docker("run", "-d", "--name", nome, "--network", f"container:{BANCO}", "--cpus", str(cpus), *montar,
           "-v", f"{CACHE}:/hf", *[x for k, v in env.items() for x in ("-e", f"{k}={v}")],
           f"leis-rag-memoria:{imagem}", "python", "-c", SERVIDOR)
    try:
        for _ in range(60):
            if subprocess.run(["docker", "exec", nome, "python", "-c",
                               "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/api/health')"],
                              capture_output=True).returncode == 0:
                break
            time.sleep(1)
        else:
            raise SystemExit("servidor não subiu:\n" + docker("logs", nome))
        r = {"parado": memoria(nome)}
        chamar = lambda qs: json.loads(docker("exec", "-i", nome, "python", "-c", CLIENTE, entrada=json.dumps(qs)))
        r["primeira_busca_ms"] = round(chamar(["aquecimento da busca"])[0])
        tempos = chamar([p["pergunta"] for a in ARQUIVOS for p in perguntas(a)])
        r["depois_de_102_buscas"] = memoria(nome)
        r["busca_ms"] = {"p50": round(statistics.median(tempos)), "max": round(max(tempos))}
        r["qualidade"] = json.loads(docker("exec", nome, "python", "-c", QUALIDADE, *ARQUIVOS).splitlines()[-1])
        return r
    finally:
        subprocess.run(["docker", "rm", "-f", nome], capture_output=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--gravar", type=Path, help="grava o JSON neste arquivo")
    ap.add_argument("--cpus", type=int, default=2, help="vCPUs do contêiner")
    args = ap.parse_args()
    saida = {"quando": datetime.now(timezone.utc).isoformat(timespec="seconds"), "cpus": args.cpus, "variantes": {}}
    sql = "SELECT pg_database_size('leis'), pg_total_relation_size('passages'), count(embedding) FROM passages"
    banco, trechos, vetores = docker("exec", BANCO, "psql", "-U", "leis", "-d", "leis", "-Atc", sql).split("|")
    saida["banco"] = {"total_mb": round(int(banco) / 1e6), "trechos_mb": round(int(trechos) / 1e6), "vetores": int(vetores)}
    for imagem in dict.fromkeys(v[0] for v in VARIANTES.values()):
        docker("build", "-q", "-f", str(RAIZ / "avaliacao/memoria.Dockerfile"), "--build-arg", f"VARIANTE={imagem}",
               "-t", f"leis-rag-memoria:{imagem}", str(RAIZ))
    for nome, (imagem, ambiente) in VARIANTES.items():
        medir(imagem, ambiente, args.cpus)   # descartada: baixa o modelo e aquece o cache de disco
        r = saida["variantes"][nome] = medir(imagem, ambiente, args.cpus)
        r["imagem_mb"] = round(int(docker("image", "inspect", "-f", "{{.Size}}", f"leis-rag-memoria:{imagem}")) / 1e6)
        print(nome, json.dumps(r, ensure_ascii=False), flush=True)
    if args.gravar:
        args.gravar.write_text(json.dumps(saida, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(saida["banco"]))


if __name__ == "__main__":
    main()
