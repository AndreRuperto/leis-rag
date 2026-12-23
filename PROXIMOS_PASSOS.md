# Próximos passos

**Data:** 22/12/2026 · **Branch:** `main` (PRs 18 a 22 mergeados)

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

## Estado
- Banco local `leis-rag-aval`: `leis` tem os vetores int8 (os que o app usa); `leis_fp32` guarda os do PyTorch.
- Site no ar: versão do PR 22 (`e4bf9488655` em `deploy/railway-slim`), 16 leis, vetores desligados. As 102 perguntas do
  gabarito respondem igual ao banco local por palavras: top 5 de 26% (57 perguntas) e 16% (45).
- Com mais leis e só palavras, algumas buscas pioraram: em "liberdade de expressão", o Art. 5º caiu do 1º para o 5º lugar.
  No banco local, com os vetores ligados, ele volta ao 1º.
- Cópia do banco do site antes da carga: `C:\backup-leis-rag\2026-12-22-site-antes-das-16-leis.jsonl.gz` (só no PC).
- O banco (`leis-db`) não tem endereço público: `python -m app.transfer` roda dentro do `leis-web`, por `railway ssh`, com o
  arquivo enviado pela entrada do comando. O SSH às vezes responde `unavailable` sem rodar nada; é só repetir.
- **Atenção:** o serviço `leis-indexador` usa o mesmo banco e roda todo domingo às 3h (`app.official_import`: penal, civil, CLT,
  CDC). Até agora nada dele entrou no banco. Se um dia conseguir, cria cópias dessas leis em `dados/federal/codigos/`, sem vetor.
- O Railway passou a pedir aprovação para publicar (`NEEDS_APPROVAL`): depois de um merge que mude `app/` ou o `Dockerfile`,
  o André aprova a publicação mais recente do `leis-web`. O status do GitHub fica em "in_progress" e não serve para conferir;
  usar `railway deployment list --service leis-web`. Causa não confirmada (os commits são do `github-actions[bot]`).
- A importação pelos sites do governo (fase 0 do plano) não é mais necessária para os códigos: o texto está em `dados/`.

## Próximos, em ordem
- [ ] **Decisão pendente do André:** ligar os vetores no site com as 16 leis (cerca de US$ 2 a mais por mês, só de memória)
  - Opinião do Claude: ligar, já com as 16 leis. Segunda opinião (22/12/2026): também ligar, em duas etapas.
  - Contra: quase ninguém usa o site, o gabarito não foi revisado e o top 5 ainda erra cerca de 4 em 10.
- [ ] Se sim, com o código desta branch já no ar:
  - No Railway: `INSTALL_EMBEDDINGS=1` e `EMBEDDINGS_ENABLED=1`, repetir as 102 perguntas lá e desligar se perder mais de 3
    acertos no top 5 em algum conjunto
  - Voltar atrás: desligar `EMBEDDINGS_ENABLED`; para voltar também os dados, `importar` o backup com `--remover-outras`
  - Memória: o `leis-web` tem teto de 500 MB. No ensaio, com esse teto e até 40 buscas juntas, o serviço não caiu
- [ ] André decide: desligar o agendamento do `leis-indexador`, que ficou sem função com as leis já no banco
- [ ] Rodar no CI o teste com o modelo real (hoje ele é pulado lá, por falta das dependências)
- [ ] Tirar palavras comuns da busca por palavras ("quem", "posso", "quantos"), que puxam artigos errados
- [ ] Testar um reordenador (reranker) sobre os 50 primeiros e pôr o nome da lei no texto do vetor
- [ ] Revisar o gabarito com alguém do direito
- [ ] Demonstração da IA sem código de acesso, com teto de gasto; tela e README com o antes e depois
