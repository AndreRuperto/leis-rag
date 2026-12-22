# Próximos passos

**Data:** 22/12/2026 · **Branch:** `feat/perguntas-novas` (PR aberto, espera o merge do André)

## Feito
- [x] 57 perguntas com gabarito conferido no texto e script de medição (`avaliacao/`)
- [x] 16 leis no banco local (Constituição + 15), todas marcadas "compilada (texto vigente)" no acervo
- [x] Importador: artigos acima do 999 recebiam rótulo cortado ("Art. 1.829" virava "Art. 1")
- [x] Vetores ligados no banco local e medidos: top 5 de 14% para 47% (tabela em `docs/measurements/README.md`)
- [x] Suporte aos prefixos do modelo E5 (`encode_texts`)
- [x] 45 perguntas de confirmação: E5 com palavras em 0,25 virou padrão (top 5 de 38% para 62%)

## Estado
- O site no ar não mudou: segue só com a Constituição, por palavras.
- A importação pelos sites do governo (fase 0 do plano) não é mais necessária para os códigos: o texto está em `dados/`.

## Próximos, em ordem
- [ ] Tirar palavras comuns da busca por palavras ("quem", "posso", "quantos"), que puxam artigos errados
- [ ] Testar um reordenador (reranker) sobre os 50 primeiros e pôr o nome da lei no texto do vetor
- [ ] Revisar o gabarito com alguém do direito
- [ ] Decidir como ter vetores em produção (memória e custo no Railway) e subir as 16 leis, com o sim do André
- [ ] Demonstração da IA sem código de acesso, com teto de gasto; tela e README com o antes e depois
