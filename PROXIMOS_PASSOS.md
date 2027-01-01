# Próximos passos

## 31/12/2026 · `feat/contexto-nos-vetores` (fora do ar)
- [x] Lei, capítulo e artigo na frente do trecho ao calcular o vetor: top 5 de 27 para 30 em 45 perguntas novas, 36 e 36 nas 57
  e de 26 para 28 nas de confirmação (`docs/measurements/README.md`)
- [x] Merge (PR 36, 01/01/2027). Sozinho, não muda o site: os vetores de lá continuam os antigos e funcionam
- [x] Vetores das 17 leis refeitos no PC, com a 15.040, no banco local `leis_contexto`: top 5 de 30, 35 e 27 (soma 92, contra 89 hoje)
- [x] CC e CLT atualizados pelo texto compilado do normas.leg.br (01/01/2027): arts. 441-A a 441-M da CLT e art. 206 do CC. A Lei 8.213
  não mudou na fonte e ficou com a data antiga de propósito. Os avisos da licença-paternidade agora seguem a marca "Vide Lei nº 15.371"
  do texto, e não só a data da coleta. Medição igual: 30, 35 e 27
- [x] Merge e publicação (PR 37). **Tinha que vir antes da carga**: com o código antigo, a data nova da CLT apagaria os avisos
- [x] Carga no site (01/01/2027, com o sim do André): 17 leis, 7.757 trechos, todos com vetor. Medido no site, por HTTP, top 5 antes e
  depois: 27 → 30, 36 → 35 e 25 → 27 (soma de 88 para 92 em 147). Avisos dos arts. 473, 392, 592 e 757 conferidos depois da carga
- Voltar atrás: `C:\backup-leis-rag\2027-01-01-site-antes-das-17-leis.jsonl.gz`, com `importar`, `--backup` e `--remover-outras`
- [ ] Antes da próxima carga, baixar o consumo de memória do `app.transfer`: o pico foi de 490 MB num teto de 500 MB (nenhum processo caiu).
  Ideia: ler o arquivo lei por lei, em vez de tudo de uma vez
- [ ] Quando a fonte trouxer o texto novo da licença-paternidade (CLT e Lei 8.213), recoletar. Ver também a Constituição e as outras 13 leis

## 29/12/2026 · `feat/trava-citacao` (PR 27 aberto, sem deploy)
- [x] Trava em código contra citação inventada (`app/citacoes.py`), com o campo novo `citation_check`
- [x] Citação fora dos trechos é procurada no acervo inteiro (`Collection`, em `app/search.py`). Achou: aviso discreto com o
  texto do artigo (`no_acervo`). Não achou: `sem_apoio` (alerta em `answer`) ou `nao_verificada` (com web, em `warning`)
- [x] ADCT separado da Constituição, que repete os números; a conferência lê o trecho mostrado inteiro, sem o corte de 3.000
- [x] Medido com 31 respostas reais: alertas caíram de 18 para 3, os três por lei fora do acervo. Das 103 citações falsas
  postas nelas, 103 pegas. Respostas do `gpt-5.6-luna` pelo Codex, não do modelo do site
- [x] Tela conferida no navegador em 390 e 1280 px
- [ ] Medir de novo com o modelo do site, depois da publicação
- Não confere: incisos, alíneas, súmulas e julgados, artigos do meio de um intervalo, lei citada só por apelido fora de
  `app/referencia.py`, nem se a afirmação sobre o artigo está certa. Artigo citado sem lei vale pela última lei citada antes

**Data:** 27/12/2026 · **Branch:** `fix/codigos-artigo-e-vigencia` (PR 25, em revisão, fora do ar; `main` com os PRs 18 a 24)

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
- [x] 23/12/2026: data da coleta em cada resultado, no ar; as 16 leis com data no banco do site desde 14h24
- [x] 23/12/2026: páginas HTML com `Cache-Control: no-cache`, para o navegador não mostrar versão antiga depois de publicar;
  no ar desde 19h e conferido em `/`, `/sobre` e `/sobre/` (PR 24)

## Em revisão nesta branch
- [x] Busca por número: "art. 121 do Código Penal", "CC 186" ou "art. 49 da Lei 8.078" traz o artigo em primeiro (`app/referencia.py`)
- [x] "CC 186" e outras buscas só com sigla e número davam erro 500 no banco; agora respondem
- [x] Avisos de vigência no cartão e no contexto da IA, conferidos no Planalto em 27/12/2026 (`app/vigencia.py`):
  seguros do Código Civil (757 a 802 e 206, § 1º, II) revogados pela Lei 15.040/2024; § 6º do art. 206 (Lei 15.579/2026);
  licença-paternidade de 5 dias até 31/12/2026 e 10 a partir de 01/01/2027 (Lei 15.371/2026). A troca de ano é automática.
- [x] Cartão com o nome do código no título e sem asteriscos
- [x] Lei 15.040/2024 na lista de indexação (`avaliacao/leis.json`); ainda falta gerar os vetores e carregar

Para publicar:
1. Merge na `main` e aprovar a publicação do `leis-web` no Railway. Só isso já põe no ar tudo acima, menos o texto da Lei 15.040:
   não mexe no banco nem nos vetores.
2. Conferir no site: `art. 121 do código penal`, `CC 186`, `art. 757 do código civil` e `licença-paternidade`.
3. Depois, no PC: `EMBEDDINGS_ENABLED=1 python -m avaliacao.indexar`, medir com `python -m avaliacao.avaliar`
   e carregar com `app.transfer` (com `--backup`).
4. Recoleta de CC, CLT e Lei 8.213: feita em 01/01/2027, ver o começo deste arquivo.

## Estado
- Banco local `leis-rag-aval`: `leis` tem os vetores int8 (os que o app usa); `leis_fp32` guarda os do PyTorch.
- Site no ar: versão do PR 24 (`c618699153b` em `deploy/railway-slim`), 16 leis até 01/01/2027 e 17 desde então, **vetores ligados** (`INSTALL_EMBEDDINGS=1` e
  `EMBEDDINGS_ENABLED=1` no `leis-web`). Medido no próprio site, por HTTP, uma rodada:

  | Acertos no top 5 | Por palavras | Com vetores | No PC, com vetores |
  |---|---|---|---|
  | 57 perguntas | 15 (26%) | 36 (63%) | 36 (63%) |
  | 45 perguntas | 7 (16%) | 25 (56%) | 26 (58%) |

  Tempo por busca visto do PC: p50 de 415 ms antes e 418 ms depois. Memória: pico de 348 MB no contêiner (teto de 500 MB),
  com até 10 buscas juntas e nenhum erro.
- Desligar os vetores: `EMBEDDINGS_ENABLED=0` no `leis-web`; a busca volta para as palavras. Voltar também os dados: `importar`
  o backup com `--remover-outras`.
- Cópia do banco do site antes da carga das datas, já com as 16 leis e os vetores:
  `C:\backup-leis-rag\2026-12-23-site-antes-das-datas.jsonl.gz` (só no PC).
- Cópia do banco do site antes das 16 leis: `C:\backup-leis-rag\2026-12-22-site-antes-das-16-leis.jsonl.gz` (só no PC).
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
- [ ] A cada trimestre: recoletar as leis em `dados/`, medir com as perguntas e carregar com `app.transfer`
- [ ] Rodar no CI o teste com o modelo real (hoje ele é pulado lá, por falta das dependências)
- [ ] Testar vetores sozinhos em perguntas comuns, mantendo as palavras para buscas curtas ("Art. 5º", "Lei 8.078"); pede perguntas novas
- [ ] Perguntas do dia a dia em que o artigo certo não aparece nos 8 primeiros (medido no site em 27/12/2026, 9 de 32): incapaz (CC 3 e 4),
  home office (CLT 75-B e 75-C), acordo de saída (CLT 484-A), perseguição (CP 147-A), injúria (CP 140), ameaça (CP 147), CDC 10, 14 e 28
- [ ] Leis que alteram outras (como a 15.371) têm artigos entre aspas, e o importador os separa como se fossem dela
- [ ] Testar um reordenador (reranker) sobre os 50 primeiros e pôr o nome da lei no texto do vetor
- [ ] Revisar o gabarito com alguém do direito
- [ ] Demonstração da IA sem código de acesso, com teto de gasto; tela e README com o antes e depois
