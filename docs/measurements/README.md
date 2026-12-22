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
python -m pip install -r app/requirements-embeddings.txt   # avaliacao/requirements.txt para outros modelos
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

## Memória e custo dos vetores no servidor (22/12/2026)
Quanto custaria ligar a busca por significado no site. Contêiner Linux no PC com 2 CPUs (i5-12400F), 16 leis no banco,
servidor do app, 102 perguntas por HTTP. Script: `avaliacao/memoria.py` no commit `47eb5d1ff44`; bruto: `2026-12-22-memoria.json`.

| Versão | Memória própria | Com arquivos mapeados | Pico | 1ª busca | Busca p50 | Top 5 (57 / 45) | Imagem |
|---|---|---|---|---|---|---|---|
| Sem vetores (hoje) | 61 MB | 83 MB | 83 MB | 0,03 s | 37 ms | 26% / 16% | 0,29 GB |
| PyTorch (CPU) | 719 MB | 958 MB | 958 MB | 9,7 s | 84 ms | 60% / 62% | 2,22 GB |
| ONNX fp32 | 871 MB | 926 MB | 1.231 MB | 2,5 s | 93 ms | 60% / 62% | 0,55 GB |
| ONNX int8 | 494 MB | 549 MB | 621 MB | 1,3 s | 74 ms | 58% / 58% | 0,55 GB |

Custo a mais por mês com o serviço sempre ligado, só de memória, a US$ 10 por GB (preço em
https://docs.railway.com/reference/pricing/plans, lido em 22/12/2026). A faixa vai da memória própria à memória com arquivos
mapeados, porque não sabemos qual delas o Railway cobra:

| Versão | A mais que hoje |
|---|---|
| ONNX int8 | US$ 4,2 a 4,6 |
| PyTorch (CPU) | US$ 6,4 a 8,5 |
| ONNX fp32 | US$ 7,9 a 8,2 |

O banco com as 16 leis e os vetores ocupa 46 MB. O servidor só calcula o vetor da pergunta: os das leis podem ser gerados no PC.

Limites:
- Uma rodada por versão, depois de uma descartada para aquecer. Uma busca por vez, sem carga simultânea.
- O int8 perde 1 acerto no top 5 em 57 perguntas e 2 em 45. As leis foram indexadas com o modelo normal (PyTorch), e o arquivo
  é feito para processadores com VNNI: no do Railway, tempo e resultado podem mudar.
- A conta não inclui CPU, tráfego nem a memória do Postgres. Não medimos o serviço dormindo nem a imagem que o `Dockerfile`
  gera hoje com `INSTALL_EMBEDDINGS=1`, que não pede o PyTorch só para CPU.

## ONNX int8 dentro do app (22/12/2026)
O app passou a usar o E5 pelo ONNX Runtime (`app/onnx_encoder.py`), ainda desligado por padrão. Mudou desde a medição acima:
- `sentencepiece` no lugar de `tokenizers`: os mesmos tokens nos 7.607 trechos e nas 102 perguntas, com menos memória
  (carregar o tokenizador custou 52 MB em vez de 294 MB). Só difere em texto com espaço no fim ou com marcadores do
  modelo digitados, como `<s>`; o app já tira os espaços das pontas.
- As leis também são indexadas com o int8. Regra escrita antes de medir: usar o int8 nas leis, a menos que ele perdesse
  mais de 1 acerto no top 5 em algum dos dois conjuntos.

| Leis indexadas com (pergunta sempre em int8) | Top 5 (57 / 45) | Top 10 (57 / 45) | MRR@10 (57 / 45) |
|---|---|---|---|
| Modelo normal (PyTorch) | 58% / 58% | 67% / 67% | 0,440 / 0,348 |
| **int8 (adotado)** | 63% / 58% | 72% / 71% | 0,476 / 0,349 |

Imagem do `Dockerfile`, mesmas condições de antes. Script: `python -m avaliacao.memoria`; bruto: `2026-12-22-memoria-app.json`.

| Versão | Memória própria | Com arquivos mapeados | Pico | 1ª busca | Busca p50 | Imagem |
|---|---|---|---|---|---|---|
| Sem vetores (hoje) | 61 MB | 83 MB | 83 MB | 0,04 s | 43 ms | 0,30 GB |
| ONNX int8 no app | 251 MB | 301 MB | 371 MB | 1,0 s | 74 ms | 0,75 GB |

Custo a mais, na mesma conta (só memória, sempre ligado): US$ 1,9 a 2,2 por mês. Antes da troca do tokenizador eram US$ 4,2 a 4,6.
Os limites da seção anterior continuam valendo. As perguntas são as mesmas já usadas para escolher o modelo, então servem
para ver que nada piorou, não para provar que o int8 nas leis é melhor. Bruto da primeira tabela:
`2026-12-22-onnx-leis-*.json` (`avaliar.py`, no Windows).
