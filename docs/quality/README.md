# Qualidade dos dados

Um relatório por ato carregado, gerado por `eleicoes-pt validate <ato> --report` sobre as tabelas
processadas. Os relatórios não são editados à mão: para os atualizar corre-se `just validate <ato>`.

| Ato | Resultado | Relatório |
|---|---|---|
| Autárquicas de 1 de outubro de 2017 | aprovado: 0 erros, 42 avisos | [al-2017-10-01.md](al-2017-10-01.md) |
| Autárquicas de 26 de setembro de 2021 | aprovado: 0 erros, 280 avisos | [al-2021-09-26.md](al-2021-09-26.md) |

Como ler:

- **Erro** é uma falha do pipeline e reprova o ato: chaves repetidas, linhas sem proveniência,
  território desconhecido, cobertura incompleta, colunas pessoais não permitidas.
- **Aviso** é uma incoerência da própria fonte. Os valores são publicados tal como a fonte os dá e
  cada caso fica listado; nada é corrigido.
- **Info** são factos úteis: diferenças entre o apuramento provisório e o definitivo, linhas ligadas
  ao território pelo nome, exceções anotadas pela fonte.

As regras estão no [ADR 0007](../adr/0007-territorio-e-validacao.md). Os relatórios não contêm nomes
de pessoas.
