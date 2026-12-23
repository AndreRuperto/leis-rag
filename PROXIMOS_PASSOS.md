# Próximos passos

**Data:** 22/12/2026 · **Branch:** `feat/palavras-comuns-e-data-coleta` (PRs 18 a 22 na `main`)

## Feito
- [x] 57 perguntas com gabarito conferido no texto e script de medição (`avaliacao/`)
- [x] 16 leis no banco local (Constituição + 15), todas marcadas "compilada (texto vigente)" no acervo
- [x] Importador: artigos acima do 999 recebiam rótulo cortado ("Art. 1.829" virava "Art. 1")
- [x] Vetores ligados no banco local e medidos: top 5 de 14% para 47% (tabela em `docs/measurements/README.md`)
- [x] Suporte aos prefixos do modelo E5 (`encode_texts`)
- [x] 45 perguntas de confirmação: E5 com palavras em 0,25 virou padrão (top 5 de 38% para 62%)
- [x] Memória e custo dos vetores medidos no PC (`avaliacao/memoria.py`)
- [x] ONNX int8 no app, desligado por padrão: 251 MB em vez de 494, top 5 de 63% e 58% (`app/onnx_encoder.py`)
- [x] Comando de carga entre bancos (`python -m app.transfer --help`), ensaiado em banco vazio e em outro igual ao do site
- [x] Se o modelo falhar, a busca volta para as palavras; `/api/stats` mostra `semantic_search` (`off`, `not_loaded`, `ready`, `failed`)
- [x] A importação da partida só carrega o modelo se houver o que indexar, e refaz lei sem vetor quando os vetores estão ligados
- [x] 22/12/2026, 23h35: 16 leis com vetores no banco do site (7.607 trechos, nenhum sem vetor), ainda por palavras
- [x] 22/12/2026, 23h47: vetores ligados no site e conferidos com as 102 perguntas
- [x] 23/12/2026: palavras comuns testadas e **não adotadas** (pioraram o top 5; ver `docs/measurements/README.md`)
- [x] 23/12/2026: data da coleta em cada resultado, na branch; falta mergear e levar as datas ao banco do site

## Estado
- Banco local `leis-rag-aval`: `leis` tem os vetores int8 (os que o app usa); `leis_fp32` guarda os do PyTorch.
- Site no ar: versão do PR 22 (`e4bf9488655` em `deploy/railway-slim`), 16 leis, **vetores ligados** (`INSTALL_EMBEDDINGS=1` e
  `EMBEDDINGS_ENABLED=1` no `leis-web`). Medido no próprio site, por HTTP, uma rodada:

  | Acertos no top 5 | Por palavras | Com vetores | No PC, com vetores |
  |---|---|---|---|
  | 57 perguntas | 15 (26%) | 36 (63%) | 36 (63%) |
  | 45 perguntas | 7 (16%) | 25 (56%) | 26 (58%) |

  Tempo por busca visto do PC: p50 de 415 ms antes e 418 ms depois. Memória: pico de 348 MB no contêiner (teto de 500 MB),
  com até 10 buscas juntas e nenhum erro.
- Desligar os vetores: `EMBEDDINGS_ENABLED=0` no `leis-web`; a busca volta para as palavras. Voltar também os dados: `importar`
  o backup com `--remover-outras`.
- Cópia do banco do site antes da carga: `C:\backup-leis-rag\2026-12-22-site-antes-das-16-leis.jsonl.gz` (só no PC).
- O banco (`leis-db`) não tem endereço público: `python -m app.transfer` roda dentro do `leis-web`, por `railway ssh`, com o
  arquivo enviado pela entrada do comando. O SSH às vezes responde `unavailable` sem rodar nada; é só repetir.
- O serviço `leis-indexador` foi **removido do Railway em 23/12/2026**, com o sim do André: as 8 execuções agendadas falharam e as
  leis já estão no banco. O código (`app/official_import.py`) continua aqui. Para recriar: branch `deploy/railway-slim`, build
  Railpack, reinício `NEVER`, região `us-east4`, variáveis `DATABASE_URL`, `EMBEDDINGS_ENABLED` e `PYTHONUNBUFFERED`, comando
  `python -m app.official_import --codes penal,civil,clt,cdc --dry-run`. Sem volume.
- O Railway passou a pedir aprovação para publicar (`NEEDS_APPROVAL`): depois de um merge que mude `app/` ou o `Dockerfile`,
  o André aprova a publicação mais recente do `leis-web`. O status do GitHub fica em "in_progress" e não serve para conferir;
  usar `railway deployment list --service leis-web`. Causa não confirmada (os commits são do `github-actions[bot]`).
- A importação pelos sites do governo (fase 0 do plano) não é mais necessária para os códigos: o texto está em `dados/`.

## Próximos, em ordem
- [ ] Conferir a fatura do Railway depois de uma semana (a estimativa era US$ 2 a mais por mês, só de memória)
- [ ] Data da coleta no site, depois do merge e da publicação:
  - O site cria a coluna `collected_at` e preenche a da Constituição sozinho ao iniciar; as outras 15 leis ficam sem data
  - Com o sim do André: exportar do banco local, levar ao `leis-web` e `importar --backup ... --sim`, como na carga de 22/12
- [ ] A cada trimestre: recoletar as leis em `dados/`, medir com as perguntas e carregar com `app.transfer`
- [ ] Rodar no CI o teste com o modelo real (hoje ele é pulado lá, por falta das dependências)
- [ ] Testar vetores sozinhos em perguntas comuns, mantendo as palavras para buscas curtas ("Art. 5º", "Lei 8.078"); pede perguntas novas
- [ ] No cartão do resultado, `**Art. 18.**` aparece com os asteriscos, e o título não diz "Código de Defesa do Consumidor"
- [ ] Testar um reordenador (reranker) sobre os 50 primeiros e pôr o nome da lei no texto do vetor
- [ ] Revisar o gabarito com alguém do direito
- [ ] Demonstração da IA sem código de acesso, com teto de gasto; tela e README com o antes e depois
