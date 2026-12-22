# Medições da busca

57 perguntas em linguagem comum (`avaliacao/perguntas.txt`), cada uma com o artigo certo. O script confere se o
trecho do gabarito existe no artigo, no texto da lei. Acerto: algum trecho do artigo certo entre os k primeiros.
Pergunta cuja lei não está no índice conta como erro. Medido em 21/12/2026, banco local, modelo em CPU, uma rodada.

| # | Configuração | 1º lugar | Top 5 | Top 10 | MRR@10 | Tempo p50 |
|---|---|---|---|---|---|---|
| 1 | Só a Constituição, por palavras (igual à produção) | 9% | 14% | 14% | 0,107 | 16 ms |
| 2 | 16 leis, por palavras | 5% | 26% | 37% | 0,142 | 40 ms |
| 3 | 16 leis, palavras + vetores (MiniLM, padrão do projeto) | 28% | 47% | 58% | 0,376 | 105 ms |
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
