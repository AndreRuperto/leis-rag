"""Experimento de 23/12/2026: tirar palavras comuns da busca por palavras. Não muda o app; o resultado foi negativo.

Compara a busca atual com as variantes A e B descritas em docs/measurements/README.md, nos três conjuntos.
  EMBEDDINGS_ENABLED=1 python -m avaliacao.palavras_comuns docs/measurements/ARQUIVO.json
"""
import json,os,re,sys
from concurrent.futures import ThreadPoolExecutor
import app.search as b
from app.db import connection
from avaliacao.avaliar import grupos
from avaliacao.gabarito import normal,perguntas
COM=set("""posso pode podem podemos podia poderia preciso precisa precisam precisava devo deve devem deveria quero quer querem consigo consegue
quanto quanta quantos quantas quais qual quem onde quando porque ser ter ficar fica fazer faz fazem dar acontece
alguém algum alguma algo coisa sobre""".split())
FS=("perguntas.txt","perguntas-confirmacao.txt","perguntas-palavras-comuns.txt")
src=open("app/search.py",encoding="utf-8").read()
def variante(v):
    s=src
    if v!="base":
        s=s.replace('    words = re.findall(r"[^\\W\\d_]{3,}", question.lower(), flags=re.UNICODE)[:14]\n','    words = _w(question)\n    webq = _q(question)\n'); assert "_w(question)" in s
        if v=="B":
            s=s.replace("            question, or_query, question, or_query,\n","            webq, or_query, webq, or_query,\n"); assert "webq, or_query, webq" in s
    import types; m=types.ModuleType("app.sv_"+v); m.__package__="app"
    def w(q):
        t=re.findall(r"[^\W\d_]{3,}",q.lower()); return ([x for x in t if x not in COM] or t)[:14]
    def wq(q):
        if '"' in q: return q
        r=re.sub(r"[^\W\d_]+",lambda k:"" if k[0].lower() in COM else k[0],q); return r if re.search(r"\w{3}",r) else q
    m._w=w; m._q=wq; exec(compile(s,v,"exec"),m.__dict__); return m
with connection() as c:
    cache={}; itens={}
    for f in FS:
        itens[f]=[]
        for p in perguntas(f):
            ids=set()
            for a in p["aceitos"]:
                if a["path"] not in cache: cache[a["path"]]=grupos(c,a["path"])
                for n,t,i in cache[a["path"]]:
                    if n==a["artigo"] and normal(a["trecho"]) in t: ids|=i
            assert ids,p; itens[f].append((p["pergunta"],ids))
os.environ["EMBEDDINGS_ENABLED"]="1"; vetor={}
for f in FS:
    for q,_ in itens[f]: vetor[q]=b.question_vector(q)
out={}
for v in("base","A","B"):
    m=variante(v)
    for modo in("palavras","vetores"):
        m.question_vector=(lambda q:vetor[q]) if modo=="vetores" else (lambda q:None)
        for f in FS:
            with ThreadPoolExecutor(4) as x: r=list(x.map(lambda z:next((i for i,k in enumerate(m.search(z[0],limit=10),1) if k["id"] in z[1]),None),itens[f]))
            out[f"{v}|{modo}|{f}"]=r
            print(f"{v:5}{modo:9}{f:34} 1º {sum(p==1 for p in r):3} top5 {sum((p or 99)<=5 for p in r):3}/{len(r)} top10 {sum(p is not None for p in r):3} mrr {sum(1/p for p in r if p)/len(r):.3f}")
json.dump(out,open(sys.argv[1],"w"))
