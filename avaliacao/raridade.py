"""Experimento de 23/12/2026: vetores sozinhos e BM25 (palavra rara vale mais) contra a busca atual. Não muda o app.

  EMBEDDINGS_ENABLED=1 python -m avaliacao.raridade docs/measurements/ARQUIVO.json
"""
import json,math,sys
from collections import defaultdict
import numpy as np
import app.search as b
from app.db import connection
from avaliacao.avaliar import grupos
from avaliacao.gabarito import normal,perguntas
FS=("perguntas.txt","perguntas-confirmacao.txt","perguntas-palavras-comuns.txt")
with connection() as c:
    ps=c.execute("select id,embedding::text from passages order by id").fetchall()
    E=np.array([json.loads(x[1]) for x in ps]); I=[x[0] for x in ps]
    post=defaultdict(dict); L=defaultdict(int)
    for i,l,n in c.execute("select p.id,u.lexeme,cardinality(u.positions) from passages p, unnest(p.search_vector) u"): post[l][i]=n; L[i]+=n
    av=sum(L.values())/len(ps); N=len(ps); cache={}; it={}
    for f in FS:
        it[f]=[]
        for p in perguntas(f):
            ids=set()
            for a in p["aceitos"]:
                if a["path"] not in cache: cache[a["path"]]=grupos(c,a["path"])
                for n,t,i in cache[a["path"]]:
                    if n==a["artigo"] and normal(a["trecho"]) in t: ids|=i
            q=p["pergunta"]; lx=[r[0] for r in c.execute("select lexeme from unnest(to_tsvector('portuguese',%s))",(q,))]
            s=defaultdict(float)
            for w in lx:
                d=post.get(w,{}); idf=math.log(1+(N-len(d)+.5)/(len(d)+.5))
                for i,n in d.items(): s[i]+=idf*n*2.2/(n+1.2*(.25+.75*L[i]/av))
            bm=sorted(s,key=lambda i:-s[i])[:50]
            v=E@np.array(json.loads(b.question_vector(q))); vt=[I[k] for k in np.argsort(-v)[:50]]
            it[f].append((ids,bm,vt))
out={}
def fus(bm,vt,w):
    s=defaultdict(float)
    for r,p in((bm,w),(vt,1)):
        for k,i in enumerate(r,1): s[i]+=p/(60+k)
    return sorted(s,key=lambda i:-s[i])[:10]
for nome,g in [("só BM25",lambda x,y:x[:10]),("só vetores",lambda x,y:y[:10])]+[(f"BM25 {w}",lambda x,y,w=w:fus(x,y,w)) for w in(.25,.5,1)]:
    for f in FS:
        r=[next((k for k,i in enumerate(g(bm,vt),1) if i in ids),None) for ids,bm,vt in it[f]]; out[nome+"|"+f]=r
        print(f"{nome:11}{f:32} 1º {sum(p==1 for p in r):3} top5 {sum((p or 99)<=5 for p in r):3}/{len(r)} mrr {sum(1/p for p in r if p)/len(r):.3f}")
json.dump(out,open(sys.argv[1],"w"))
