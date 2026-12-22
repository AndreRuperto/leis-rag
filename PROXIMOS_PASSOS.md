# Próximos passos

**Data:** 21/12/2026 · **Branch:** `feat/avaliacao-busca` (sem PR, sem merge, sem deploy)

## Feito
- [x] 57 perguntas com gabarito conferido no texto e script de medição (`avaliacao/`)
- [x] 16 leis no banco local (Constituição + 15), todas marcadas "compilada (texto vigente)" no acervo
- [x] Importador: artigos acima do 999 recebiam rótulo cortado ("Art. 1.829" virava "Art. 1")
- [x] Vetores ligados no banco local e medidos: top 5 de 14% para 47% (tabela em `docs/measurements/README.md`)
- [x] Suporte aos prefixos do modelo E5 (`encode_texts`); o modelo padrão continua o MiniLM

## Estado
- O site no ar não mudou: segue só com a Constituição, por palavras.
- A importação pelos sites do governo (fase 0 do plano) não é mais necessária para os códigos: o texto está em `dados/`.

## Próximos, em ordem
- [ ] Escrever cerca de 40 perguntas novas, sem olhar os resultados, e só então escolher modelo e peso das palavras
- [ ] Tirar palavras comuns da busca por palavras ("quem", "posso", "quantos"), que puxam artigos errados
- [ ] Testar um reordenador (reranker) sobre os 50 primeiros e pôr o nome da lei no texto do vetor
- [ ] Revisar o gabarito com alguém do direito
- [ ] Decidir como ter vetores em produção (memória e custo no Railway) e subir as 16 leis, com o sim do André
- [ ] Demonstração da IA sem código de acesso, com teto de gasto; tela e README com o antes e depois
