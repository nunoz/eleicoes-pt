# Qualidade dos dados

Um relatório por ato carregado, gerado por `eleicoes-pt validate <ato> --report` sobre as
tabelas processadas. Nem os relatórios nem este índice são editados à mão: para os
atualizar corre-se `just validate <ato>`.

| Ato | Resultado | Erros | Avisos | Relatório |
|---|---|---|---|---|
| Eleição da Assembleia Constituinte de 25 de abril de 1975 | aprovado | 0 | 2 | [ac-1975-04-25](ac-1975-04-25.md) |
| Eleições autárquicas de 12 de dezembro de 1976 | aprovado | 0 | 74 | [al-1976-12-12](al-1976-12-12.md) |
| Eleições autárquicas de 16 de dezembro de 1979 | aprovado | 0 | 22 | [al-1979-12-16](al-1979-12-16.md) |
| Eleições autárquicas de 12 de dezembro de 1982 | aprovado | 0 | 32 | [al-1982-12-12](al-1982-12-12.md) |
| Eleições autárquicas de 15 de dezembro de 1985 | aprovado | 0 | 36 | [al-1985-12-15](al-1985-12-15.md) |
| Eleições autárquicas de 17 de dezembro de 1989 | aprovado | 0 | 42 | [al-1989-12-17](al-1989-12-17.md) |
| Eleições autárquicas de 12 de dezembro de 1993 | aprovado | 0 | 118 | [al-1993-12-12](al-1993-12-12.md) |
| Eleições autárquicas de 14 de dezembro de 1997 | aprovado | 0 | 101 | [al-1997-12-14](al-1997-12-14.md) |
| Eleições autárquicas de 16 de dezembro de 2001 | aprovado | 0 | 40 | [al-2001-12-16](al-2001-12-16.md) |
| Eleições autárquicas de 9 de outubro de 2005 | aprovado | 0 | 35 | [al-2005-10-09](al-2005-10-09.md) |
| Eleições autárquicas de 11 de outubro de 2009 | aprovado | 0 | 31 | [al-2009-10-11](al-2009-10-11.md) |
| Eleições autárquicas de 29 de setembro de 2013 | aprovado | 0 | 0 | [al-2013-09-29](al-2013-09-29.md) |
| Eleições autárquicas de 1 de outubro de 2017 | aprovado | 0 | 42 | [al-2017-10-01](al-2017-10-01.md) |
| Eleições autárquicas de 26 de setembro de 2021 | aprovado | 0 | 284 | [al-2021-09-26](al-2021-09-26.md) |
| Eleições autárquicas de 12 de outubro de 2025 | aprovado | 0 | 0 | [al-2025-10-12](al-2025-10-12.md) |
| Eleição da Assembleia da República de 25 de abril de 1976 | aprovado | 0 | 3 | [ar-1976-04-25](ar-1976-04-25.md) |
| Eleição da Assembleia da República de 2 de dezembro de 1979 | aprovado | 0 | 1 | [ar-1979-12-02](ar-1979-12-02.md) |
| Eleição da Assembleia da República de 5 de outubro de 1980 | aprovado | 0 | 1 | [ar-1980-10-05](ar-1980-10-05.md) |
| Eleição da Assembleia da República de 25 de abril de 1983 | aprovado | 0 | 3 | [ar-1983-04-25](ar-1983-04-25.md) |
| Eleição da Assembleia da República de 6 de outubro de 1985 | aprovado | 0 | 3 | [ar-1985-10-06](ar-1985-10-06.md) |
| Eleição da Assembleia da República de 19 de julho de 1987 | aprovado | 0 | 1 | [ar-1987-07-19](ar-1987-07-19.md) |
| Eleição da Assembleia da República de 6 de outubro de 1991 | aprovado | 0 | 2 | [ar-1991-10-06](ar-1991-10-06.md) |
| Eleição da Assembleia da República de 1 de outubro de 1995 | aprovado | 0 | 37 | [ar-1995-10-01](ar-1995-10-01.md) |
| Eleição da Assembleia da República de 10 de outubro de 1999 | aprovado | 0 | 4 | [ar-1999-10-10](ar-1999-10-10.md) |

Como ler:

- **Erro** é uma falha do pipeline e reprova o ato: chaves repetidas, linhas sem
  proveniência, território desconhecido, cobertura incompleta, colunas pessoais não
  permitidas.
- **Aviso** é uma incoerência da própria fonte, ou um território que a fonte dá e a lista
  de referência não tem. Os valores são publicados tal como a fonte os dá e cada caso fica
  listado; nada é corrigido.
- **Info** são factos úteis: diferenças entre o apuramento provisório e o definitivo,
  linhas ligadas ao território pelo nome, exceções anotadas pela fonte.

As regras estão nos ADR [0007](../adr/0007-territorio-e-validacao.md) e
[0008](../adr/0008-territorio-ao-longo-do-tempo.md). Os relatórios não contêm nomes de
pessoas.
