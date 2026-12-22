# Medições da busca

57 perguntas em linguagem comum (`avaliacao/perguntas.txt`), cada uma com o artigo certo. O script confere se o
trecho do gabarito existe no artigo, no texto da lei. Acerto: algum trecho do artigo certo entre os k primeiros.
Pergunta cuja lei não está no índice conta como erro. Medido em 21/12/2026, banco local, modelo em CPU, uma rodada.

| # | Configuração | 1º lugar | Top 5 | Top 10 | MRR@10 | Tempo p50 |
|---|---|---|---|---|---|---|
| 1 | Só a Constituição, por palavras (igual à produção) | 9% | 14% | 14% | 0,107 | 16 ms |
| 2 | 16 leis, por palavras | 5% | 26% | 37% | 0,142 | 40 ms |
| 3 | 16 leis, palavras + vetores (MiniLM, padrão até 22/12/2026) | 28% | 47% | 58% | 0,376 | 105 ms |
| 4 | 16 leis, palavras + vetores (multilingual-e5-small) | 26% | 47% | 67% | 0,382 | ver JSON |

Experimento de peso (`*-pesos-*.json`): com o E5 e as palavras pesando 0,25, o top 5 vai de 49% para 60%. O peso foi
visto nas mesmas perguntas da medição, então pode ser sorte. Antes de adotar, confirmar com perguntas novas.

Limites: gabarito escrito com IA e sem revisão de profissional do direito; o script prova que o trecho está no
artigo, não que aquele é o único artigo certo; 57 perguntas é pouco (uma pergunta vale 1,8 ponto).

## Refazer
```bash
docker start leis-rag-aval   # ou: docker run -d --name leis-rag-aval -e POSTGRES_DB=leis -e POSTGRES_USER=leis -e POSTGRES_PASSWORD=leis_local -p 127.0.0.1:5433:5432 -v leis-rag-aval:/var/lib/postgresql/data pgvector/pgvector:pg16
export DATABASE_URL=postgresql://leis:leis_local@127.0.0.1:5433/leis DATA_DIR=dados PYTHONUTF8=1 EMBEDDINGS_ENABLED=1
python -m avaliacao.indexar            # --force ao trocar EMBEDDING_MODEL: vetores de modelos diferentes não se misturam
python -m avaliacao.avaliar --nome teste --json
python -m avaliacao.pesos
```

## Confirmação com perguntas novas (regra escrita antes de medir, 22/12/2026)
45 perguntas em `avaliacao/perguntas-confirmacao.txt`, escritas sem rodar nenhuma busca com elas.

Candidatos: MiniLM ou E5, com as palavras pesando 1 (hoje) ou 0,25. Regra: vence o maior top 5 nas perguntas novas;
empate de até uma pergunta se decide pelo MRR@10. A mudança só entra no app se o vencedor acertar pelo menos 3
perguntas a mais no top 5 do que o MiniLM com peso 1. Os outros pesos aparecem no JSON só para consulta.

**Resultado:** venceu o E5 com peso 0,25, com 28 acertos no top 5 contra 17 da configuração anterior (+11).

| Configuração, 45 perguntas novas | 1º lugar | Top 5 | Top 10 | MRR@10 |
|---|---|---|---|---|
| MiniLM, peso 1 (anterior) | 20% | 38% | 47% | 0,276 |
| MiniLM, peso 0,25 | 16% | 36% | 47% | 0,257 |
| E5, peso 1 | 20% | 42% | 62% | 0,291 |
| **E5, peso 0,25 (adotado)** | 24% | 62% | 69% | 0,377 |

Pergunta a pergunta, no top 5: 14 ganhas e 3 perdidas (quem perde o processo paga o advogado do outro; ficar com objeto roubado sabendo que é roubado é crime; quantos pontos para perder a carteira). Nas 57 perguntas antigas, a configuração adotada
faz 60% no top 5 (antes 47%) e MRR 0,456 (antes 0,376). A linha "MiniLM, peso 0,25" vem de `pesos.py`; as outras, do
app (`avaliar.py`). Os dois desempatam de forma diferente, por isso `pesos.py` pode dar uma pergunta a mais no peso 1.

Os pesos 0 e 0,1 tiveram MRR um pouco maior no E5 (0,41), mas não eram candidatos na regra. Não foram adotados.
As 45 perguntas já foram usadas para escolher: a próxima mudança precisa de perguntas novas outra vez.
