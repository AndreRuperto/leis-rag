# Próximos passos

**Data:** 22/12/2026 · **Branch:** `feat/medicao-memoria` (PR aberto, espera o merge do André)

## Feito
- [x] 57 perguntas com gabarito conferido no texto e script de medição (`avaliacao/`)
- [x] 16 leis no banco local (Constituição + 15), todas marcadas "compilada (texto vigente)" no acervo
- [x] Importador: artigos acima do 999 recebiam rótulo cortado ("Art. 1.829" virava "Art. 1")
- [x] Vetores ligados no banco local e medidos: top 5 de 14% para 47% (tabela em `docs/measurements/README.md`)
- [x] Suporte aos prefixos do modelo E5 (`encode_texts`)
- [x] 45 perguntas de confirmação: E5 com palavras em 0,25 virou padrão (top 5 de 38% para 62%)
- [x] Memória e custo dos vetores medidos no PC (`avaliacao/memoria.py`)

## Estado
- O site no ar não mudou: segue só com a Constituição, por palavras.
- A importação pelos sites do governo (fase 0 do plano) não é mais necessária para os códigos: o texto está em `dados/`.

## Próximos, em ordem
- [ ] André decide: ligar os vetores no site (sugestão: ONNX int8, cerca de US$ 4 a 5 a mais por mês)
- [ ] Se sim: pôr o ONNX no app, levar as 16 leis já com vetores para o banco e medir a memória de verdade no Railway
- [ ] Tirar palavras comuns da busca por palavras ("quem", "posso", "quantos"), que puxam artigos errados
- [ ] Testar um reordenador (reranker) sobre os 50 primeiros e pôr o nome da lei no texto do vetor
- [ ] Revisar o gabarito com alguém do direito
- [ ] Demonstração da IA sem código de acesso, com teto de gasto; tela e README com o antes e depois
