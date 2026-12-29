# Cobertura

Matriz dos atos eleitorais desde 25 de abril de 1974 e da melhor fonte oficial conhecida para cada um.
Estado em **2026-12-28**: estão carregadas as **catorze eleições autárquicas (1976–2025)**,
a **Constituinte de 1975**, as **dezoito legislativas de 1976 a 2025**, as **treze voltas das
presidenciais de 1976 a 2026**, as **europeias de 1987 a 2024**, as **quinze regionais da Madeira (1976 a
2025) e as treze dos Açores (1976 a 2024)** e os **três referendos nacionais de 1998 e 2007** — os 86 atos
gerais. Todos, exceto os referendos de 1998 e as regionais anteriores às folhas do SGMAI, têm o
apuramento provisório do SGMAI; as autárquicas de 2005, 2009, 2013, 2017, 2021 e 2025
têm também o mapa oficial da CNE, as dezoito legislativas o quadro definitivo da CNE por círculo
eleitoral e os três referendos o mapa oficial nacional. As europeias desde
1999 e as presidenciais têm o total nacional definitivo do mapa oficial, e essas europeias
também os resultados definitivos por distrito, região e estrangeiro. As regionais dos Açores de 1976 a
2020 e da Madeira de 1976 a 2004 vêm dos mapas oficiais e de um livro da CNE, só até ao círculo, e as de 1976 a 1992 só com as listas que
elegeram: ver «Assembleias Legislativas das Regiões Autónomas». As fontes estão descritas em [sources.md](sources.md) e a qualidade de cada
ato carregado em [quality/](quality/README.md).

## Estado de carga

Carregadas e validadas as **catorze eleições autárquicas, de 1976 a 2025**, nos três órgãos (CM, AM,
AF), a partir das folhas de cálculo do SGMAI: país, distritos, regiões, concelhos e freguesias. Em
2013, 2017, 2021 e 2025 está também o mapa oficial da CNE, com os eleitos. Em 2005 estão os resultados
e os eleitos do mapa oficial, que só dá nomes de territórios
([ADR 0022](adr/0022-eleitos-de-um-mapa-que-so-da-nomes.md),
[ADR 0026](adr/0026-resultados-definitivos-dos-mapas-em-pdf.md)). Em 2009 estão os resultados
e os eleitos do mapa oficial, impresso em colunas e lido pela posição na página, e da sua
retificação, que dá Oeiras e Sintra ([ADR 0028](adr/0028-retificacoes-e-blocos-recuperados-de-2009.md)); sete blocos de eleitos
que não dizem de que lista é cada nome ficam de fora
([ADR 0023](adr/0023-eleitos-de-um-mapa-impresso-em-colunas.md), [ADR 0026](adr/0026-resultados-definitivos-dos-mapas-em-pdf.md)).

| Ato | Concelhos | Freguesias | Provisório (SGMAI) | Definitivo (CNE) | Eleitos | Avisos | Relatório |
|---|---|---|---|---|---|---|---|
| Autárquicas 1976-12-12 | 304 | 4 035 | carregado | não existe | só os presidentes de câmara | 74 | [al-1976-12-12](quality/al-1976-12-12.md) |
| Autárquicas 1979-12-16 | 305 | 4 042 | carregado | não existe | só os presidentes de câmara | 33 | [al-1979-12-16](quality/al-1979-12-16.md) |
| Autárquicas 1982-12-12 | 305 | 4 050 | carregado | não existe | só os presidentes de câmara | 32 | [al-1982-12-12](quality/al-1982-12-12.md) |
| Autárquicas 1985-12-15 | 305 | 4 138 | carregado | não existe | só os presidentes de câmara | 36 | [al-1985-12-15](quality/al-1985-12-15.md) |
| Autárquicas 1989-12-17 | 305 | 4 208 | carregado | não carregado (mapa oficial por ler) | só os presidentes de câmara | 42 | [al-1989-12-17](quality/al-1989-12-17.md) |
| Autárquicas 1993-12-12 | 305 | 4 221 | carregado | não carregado (mapa oficial por ler) | só os presidentes de câmara | 118 | [al-1993-12-12](quality/al-1993-12-12.md) |
| Autárquicas 1997-12-14 | 305 | 4 241 | carregado | não carregado (mapa oficial por ler) | só os presidentes de câmara | 101 | [al-1997-12-14](quality/al-1997-12-14.md) |
| Autárquicas 2001-12-16 | 308 | 4 252 | carregado | não carregado (mapa oficial por ler) | só os presidentes de câmara | 40 | [al-2001-12-16](quality/al-2001-12-16.md) |
| Autárquicas 2005-10-09 | 308 | 4 260 | carregado | 308 CM, 308 AM, 4 259 AF | carregado: 43 302, três órgãos, do mapa oficial; 1 quadro e o seu bloco por ligar | 301 | [al-2005-10-09](quality/al-2005-10-09.md) |
| Autárquicas 2009-10-11 | 308 | 4 260 | carregado | 308 CM, 308 AM, 4 259 AF | carregado: 43 692, três órgãos, do mapa oficial e da sua retificação; 7 blocos por ler | 67 | [al-2009-10-11](quality/al-2009-10-11.md) |
| Autárquicas 2013-09-29 | 308 | 3 092 | carregado | 308 CM, 308 AM, 3 091 AF | 35 726 nomes (CNE) | 51 | [al-2013-09-29](quality/al-2013-09-29.md) |
| Autárquicas 2017-10-01 | 308 | 3 092 | carregado | 308 CM, 308 AM, 3 091 AF | 35 548 nomes (CNE) | 42 | [al-2017-10-01](quality/al-2017-10-01.md) |
| Autárquicas 2021-09-26 | 308 | 3 092 | carregado | 308 CM, 308 AM, 3 091 AF | 35 204 nomes (CNE) | 286 | [al-2021-09-26](quality/al-2021-09-26.md) |
| Autárquicas 2025-10-12 | 308 | 3 259 | carregado | 308 CM, 308 AM, 3 259 AF | 36 353 nomes (CNE) | 135 | [al-2025-10-12](quality/al-2025-10-12.md) |

Carregadas também a **Assembleia Constituinte de 1975 e as nove eleições legislativas de 1976 a
1999**, das folhas do SGMAI com uma linha por território: país, as duas regiões, 18 distritos,
concelhos e freguesias, com os mandatos por lista nos distritos e regiões.

| Ato | Concelhos | Freguesias | SGMAI (território nacional) | Emigração | Definitivo (CNE) | Avisos | Relatório |
|---|---|---|---|---|---|---|---|
| Constituinte 1975-04-25 | 304 | 4 029 | carregado | não está na folha | não carregado (mapa digitalizado por ler) | 2 | [ac-1975-04-25](quality/ac-1975-04-25.md) |
| Legislativas 1976-04-25 | 304 | 4 031 | carregado | dois círculos, no quadro da CNE | quadro por círculo | 11 | [ar-1976-04-25](quality/ar-1976-04-25.md) |
| Legislativas 1979-12-02 | 305 | 4 042 | carregado | dois círculos, no quadro da CNE | quadro por círculo | 4 | [ar-1979-12-02](quality/ar-1979-12-02.md) |
| Legislativas 1980-10-05 | 305 | 4 042 | carregado | dois círculos, no quadro da CNE | quadro por círculo | 1 | [ar-1980-10-05](quality/ar-1980-10-05.md) |
| Legislativas 1983-04-25 | 305 | 4 050 | carregado | dois círculos, no quadro da CNE | quadro por círculo | 9 | [ar-1983-04-25](quality/ar-1983-04-25.md) |
| Legislativas 1985-10-06 | 305 | 4 095 | carregado | dois círculos, no quadro da CNE | quadro por círculo | 14 | [ar-1985-10-06](quality/ar-1985-10-06.md) |
| Legislativas 1987-07-19 | 305 | 4 161 | carregado | dois círculos, no quadro da CNE | quadro por círculo | 1 | [ar-1987-07-19](quality/ar-1987-07-19.md) |
| Legislativas 1991-10-06 | 305 | 4 208 | carregado | dois círculos, no quadro da CNE | quadro por círculo | 2 | [ar-1991-10-06](quality/ar-1991-10-06.md) |
| Legislativas 1995-10-01 | 305 | 4 221 | carregado | 13 países, 17 consulados (ficheiro próprio); dois círculos no quadro da CNE | quadro por círculo | 38 | [ar-1995-10-01](quality/ar-1995-10-01.md) |
| Legislativas 1999-10-10 | 308 | 4 241 | carregado | 12 países, 17 consulados (ficheiro próprio); dois círculos no quadro da CNE | quadro por círculo | 8 | [ar-1999-10-10](quality/ar-1999-10-10.md) |

Nestes dez atos:

- as folhas não dizem que apuramento publicam; ficam marcadas como provisórias (ADR 0004) e a
  marcação é dita na tabela `fonte_nota`;
- os círculos da emigração não estão na folha: a linha nacional traz o total de mandatos da
  assembleia e uma nota a dizer que os quatro mandatos do estrangeiro não estão incluídos. Em
  1995 e 1999 a emigração vem de um ficheiro próprio do SGMAI, por continente, país e consulado
  ([ADR 0018](adr/0018-emigracao-1995-2005-e-votacao-repetida.md));
- os Açores aparecem como uma só região, mesmo em 1975 e 1976, quando eram três círculos;
- as folhas trazem a mesma lista de territórios em todos os anos e dizem quais não existiam à data
  do ato; esses não são carregados. Uma freguesia cujos votos foram contados noutra fica com a nota
  da fonte e sem valores.

### Candidatos e eleitos nomeados

Nomes carregados ([ADR 0011](adr/0011-candidaturas-e-pessoas.md)). «Listas» são as dos sítios de
resultados do SGMAI; nas autárquicas os eleitos vêm do mapa oficial da CNE.

| Ato | Nomes nas listas (SGMAI) | Com indicação de eleito ou não | Eleitos nomeados |
|---|---|---|---|
| Legislativas 1976-04-25 | — | — | 261 de 263, transcritos do mapa da CNE |
| Legislativas 1979-12-02, 1980-10-05, 1987-07-19 | — | — | 250 em cada, transcritos do mapa da CNE |
| Legislativas 1983-04-25, 1985-10-06 | — | — | 249 de 250 em cada, transcritos do mapa da CNE |
| Legislativas 1991-10-06, 1995-10-01 | — | — | 230 em cada, transcritos do mapa da CNE |
| Legislativas 1999-10-10, 2009-09-27, 2011-06-05 | sem ficheiros no sítio | — | 230 em cada, do mapa da CNE |
| Legislativas 2002-03-17 e 2005-02-20 | 76 e 68, só os círculos da emigração (ficheiro próprio) | nenhum | 230 em cada, do mapa da CNE |
| Legislativas 2015-10-04 | 4 524, efetivos e suplentes | nenhum: o sítio não nomeia eleitos | 230, do mapa da CNE |
| Legislativas 2019-10-06 | 5 979 | nenhum: o sítio não nomeia eleitos | 230, do mapa da CNE |
| Europeias 1987 a 2014 | sem ficheiros no sítio | — | 24, 24, 25, 25, 24, 22 e 21, da relação ou do mapa da CNE |
| Legislativas 2022-01-30 | 5 259; uma lista desistiu e não tem nomes | todos | 230 |
| Legislativas 2024-03-10 | 4 633 | todos | 230 |
| Legislativas 2025-05-18 | 4 757 | todos | 230 |
| Europeias 2019-05-26 | 483 | todos | 21 |
| Europeias 2024-06-09 | 478 | todos | 21 |
| Madeira 2019-09-22 | 1 598 | nenhum: o sítio não nomeia eleitos | — |
| Madeira 2023-09-24 | 1 222 | todos | 47 |
| Madeira 2024-05-26 | 1 316 | todos | 47 |
| Madeira 2025-03-23 | 1 316 | todos | 47 |
| Açores 2024-02-04 | 976, ilhas e círculo de compensação | todos | 57 |
| Autárquicas 2017-10-01 | 1 404: só o primeiro de cada lista à câmara | os 308 presidentes | 308 no sítio; três órgãos no mapa da CNE |
| Autárquicas 2021-09-26 | 1 572: idem | os 308 presidentes | 308 no sítio; três órgãos no mapa da CNE |
| Autárquicas 2025-10-12 | 1 583: idem | os 308 presidentes | 308 no sítio; três órgãos no mapa da CNE |
| Autárquicas 2013-09-29 | sem ficheiros no sítio | — | três órgãos no mapa da CNE |
| Autárquicas 2005-10-09 | sem ficheiros no sítio | — | três órgãos no mapa da CNE: 43 302 eleitos, sem as listas completas |
| Autárquicas 2009-10-11 | sem ficheiros no sítio | — | três órgãos no mapa da CNE e na sua retificação: 43 692 eleitos, sem as listas completas; faltam 7 blocos |

Onde o sítio nomeia os eleitos, o número por lista é igual aos mandatos do resultado em todos os
territórios. Nos mapas nacionais da CNE os deputados de cada lista são tantos como os mandatos que
outra fonte lhe dá, onde a há ([ADR 0029](adr/0029-mapas-nacionais-da-cne.md)). A ligação entre atos
(`eleicoes-pt link`) junta 51 356 pessoas com mais de uma candidatura, em 139 405; 132 457 das 271 862
candidaturas ficam sem ligação.

Carregadas também, das folhas do SGMAI com **uma coluna por candidato ou lista**, as presidenciais,
as legislativas desde 2002, as europeias desde 2004 e as regionais ([ADR 0009](adr/0009-estrangeiro-circulos-e-opcoes.md)):

| Ato | Concelhos | Freguesias | Estrangeiro | Avisos | Relatório |
|---|---|---|---|---|---|
| Presidenciais 1976-06-27 | 305 | 4 032 | não está na folha | 3 | [pr-1976-06-27](quality/pr-1976-06-27.md) |
| Presidenciais 1980-12-07 | 305 | 4 042 | não está na folha | 0 | [pr-1980-12-07](quality/pr-1980-12-07.md) |
| Presidenciais 1986-01-26 | 305 | 4 140 | não está na folha | 5 | [pr-1986-01-26](quality/pr-1986-01-26.md) |
| Presidenciais 1986-02-16 | 305 | 4 138 | não está na folha | 1 | [pr-1986-02-16](quality/pr-1986-02-16.md) |
| Presidenciais 1991-01-13 | 305 | 4 208 | não está na folha | 0 | [pr-1991-01-13](quality/pr-1991-01-13.md) |
| Presidenciais 1996-01-14 | 305 | 4 221 | não está na folha | 26 | [pr-1996-01-14](quality/pr-1996-01-14.md) |
| Presidenciais 2001-01-14 | 308 | 4 241 | não está na folha | 3 | [pr-2001-01-14](quality/pr-2001-01-14.md) |
| Presidenciais 2006-01-22 | 308 | 4 260 | não está na folha | 3 | [pr-2006-01-22](quality/pr-2006-01-22.md) |
| Presidenciais 2011-01-23 | 308 | 4 260 | 30 países, 71 consulados | 0 | [pr-2011-01-23](quality/pr-2011-01-23.md) |
| Presidenciais 2016-01-24 | 308 | 3 092 | 36 países, 73 consulados | 1 | [pr-2016-01-24](quality/pr-2016-01-24.md) |
| Presidenciais 2021-01-24 | 308 | 3 092 | 59 países, 99 consulados | 0 | [pr-2021-01-24](quality/pr-2021-01-24.md) |
| Presidenciais 2026-01-18 | 308 | 3 259 | 68 países, 109 consulados | 0 | [pr-2026-01-18](quality/pr-2026-01-18.md) |
| Presidenciais 2026-02-08 | 308 | 3 259 | 66 países, 107 consulados | 0 | [pr-2026-02-08](quality/pr-2026-02-08.md) |
| Legislativas 2002-03-17 | 308 | 4 252 | 12 países, 17 consulados (ficheiro próprio) | 8 | [ar-2002-03-17](quality/ar-2002-03-17.md) |
| Legislativas 2005-02-20 | 308 | 4 252 | 11 países, 17 consulados (ficheiro próprio) | 10 | [ar-2005-02-20](quality/ar-2005-02-20.md) |
| Legislativas 2009-09-27 | 308 | 4 260 | 9 países, 11 consulados | 0 | [ar-2009-09-27](quality/ar-2009-09-27.md) |
| Legislativas 2011-06-05 | 308 | 4 260 | 9 países, 11 consulados | 7 | [ar-2011-06-05](quality/ar-2011-06-05.md) |
| Legislativas 2015-10-04 | 308 | 3 092 | 12 países, 23 consulados | 0 | [ar-2015-10-04](quality/ar-2015-10-04.md) |
| Legislativas 2019-10-06 | 308 | 3 092 | 14 países, 26 consulados | 1 | [ar-2019-10-06](quality/ar-2019-10-06.md) |
| Legislativas 2022-01-30 | 308 | 3 092 | 16 países, 31 consulados (votação repetida na Europa) | 0 | [ar-2022-01-30](quality/ar-2022-01-30.md) |
| Legislativas 2024-03-10 | 308 | 3 092 | 15 países, 24 consulados | 0 | [ar-2024-03-10](quality/ar-2024-03-10.md) |
| Legislativas 2025-05-18 | 308 | 3 092 | 16 países, 17 consulados | 0 | [ar-2025-05-18](quality/ar-2025-05-18.md) |
| Europeias 1987-07-19 | 305 | 4 161 | não está no ficheiro | 1 | [pe-1987-07-19](quality/pe-1987-07-19.md) |
| Europeias 1989-06-18 | 305 | 4 183 | não está no ficheiro | 2 | [pe-1989-06-18](quality/pe-1989-06-18.md) |
| Europeias 1994-06-12 | 305 | 4 221 | não está no ficheiro | 27 | [pe-1994-06-12](quality/pe-1994-06-12.md) |
| Europeias 1999-06-13 | 308 | 4 241 | não está no ficheiro | 4 | [pe-1999-06-13](quality/pe-1999-06-13.md) |
| Europeias 2004-06-13 | 308 | 4 252 | não está na folha | 3 | [pe-2004-06-13](quality/pe-2004-06-13.md) |
| Europeias 2009-06-07 | 308 | 4 260 | 31 países, 71 consulados | 0 | [pe-2009-06-07](quality/pe-2009-06-07.md) |
| Europeias 2014-05-25 | 308 | 3 092 | 34 países, 71 consulados | 0 | [pe-2014-05-25](quality/pe-2014-05-25.md) |
| Europeias 2019-05-26 | 308 | 3 092 | 59 países, 100 consulados | 1 | [pe-2019-05-26](quality/pe-2019-05-26.md) |
| Europeias 2024-06-09 | 308 | 3 092 | 67 países, 108 consulados | 21 | [pe-2024-06-09](quality/pe-2024-06-09.md) |
| Regionais da Madeira 2007-05-06 | 11 | 54 | não se aplica | 0 | [alram-2007-05-06](quality/alram-2007-05-06.md) |
| Regionais da Madeira 2011-10-09 | 11 | 54 | não se aplica | 0 | [alram-2011-10-09](quality/alram-2011-10-09.md) |
| Regionais da Madeira 2015-03-29 | 11 | 54 | não se aplica | 0 | [alram-2015-03-29](quality/alram-2015-03-29.md) |
| Regionais da Madeira 2019-09-22 | 11 | 54 | não se aplica | 0 | [alram-2019-09-22](quality/alram-2019-09-22.md) |
| Regionais da Madeira 2023-09-24 | 11 | 54 | não se aplica | 0 | [alram-2023-09-24](quality/alram-2023-09-24.md) |
| Regionais da Madeira 2024-05-26 | 11 | 54 | não se aplica | 0 | [alram-2024-05-26](quality/alram-2024-05-26.md) |
| Regionais da Madeira 2025-03-23 | 11 | 54 | não se aplica | 0 | [alram-2025-03-23](quality/alram-2025-03-23.md) |
| Regionais dos Açores 2024-02-04 | 19 | 156 | não se aplica | 0 | [alraa-2024-02-04](quality/alraa-2024-02-04.md) |

Nestes 35 atos:

- todas as folhas dizem «escrutínio provisório»; só as legislativas têm apuramento definitivo
  carregado, e só por círculo (ver abaixo);
- as presidenciais não têm mandatos nem, nas folhas, vencedor: isso não é calculado, e vem do mapa
  da CNE. Cada volta é um ato;
- os mandatos por lista vêm nos distritos, regiões e círculos do estrangeiro (legislativas), no
  total global (europeias desde 2009), na região (Madeira) e nas ilhas e círculo de compensação
  (Açores). Em nenhum destes atos os mandatos publicados diferem do método de Hondt;
- o estrangeiro só está nas folhas das presidenciais desde 2011, das legislativas e europeias desde
  2009; os seus territórios são definidos pela fonte e não são comparáveis entre atos;
- as folhas das europeias de 2004 não trazem mandatos, que vêm do mapa da CNE; a Madeira de 2007 trá-los numa linha própria;
- as europeias de 1987 a 1999 vêm de arquivos de texto de largura fixa, com o mesmo registo das
  folhas antigas: país, regiões, distritos, concelhos e freguesias. O registo nacional avisa que
  a votação dos residentes nos países da CEE não está incluída. Os de 1987, 1989 e 1994 dão os
  mandatos de cada lista (24, 24 e 25); o de 1999 dá 25 mandatos, todos «por atribuir». Em 1989 e
  1994 a soma dos inscritos das freguesias difere da dos concelhos em dois e num concelho.

**Definitivo das legislativas** ([ADR 0010](adr/0010-definitivo-por-circulo.md)): o quadro de
resultados por círculo da CNE está carregado nas dezoito eleições de 1976 a 2025 — distritos,
regiões (em 1976, os quatro distritos insulares), os dois círculos da emigração e o total, com
votos e mandatos por lista. Em `resultado`, essas linhas são as do quadro; o país, os concelhos, as
freguesias e os consulados continuam a ser os do apuramento provisório, e cada linha diz de que
fonte e de que apuramento vem. Os círculos da emigração de 1976 a 1991, que as folhas do SGMAI não
trazem, existem por esta via.

**Emigração de 1995 a 2005 e votação repetida de 2022**
([ADR 0018](adr/0018-emigracao-1995-2005-e-votacao-repetida.md)): os ficheiros próprios do SGMAI
com o voto dos residentes no estrangeiro em 1995, 1999, 2002 e 2005 estão carregados, por
continente, país e consulado, como apuramento provisório; os dois círculos continuam a valer pelo
quadro da CNE. Em 2022, o ficheiro da votação repetida no círculo da Europa substitui o de 30 de
janeiro nas folhas que traz; os números de janeiro ficam em `resultado_fonte`. Nenhum ficheiro de
resultados catalogado fica por ler.

O que cada fonte dá:

- **SGMAI** (provisório): inscritos, votantes, brancos, nulos e votos por lista dos três órgãos em
  todos os níveis; mandatos por lista ao nível a que o órgão é eleito. A câmara e a assembleia
  municipal **por freguesia** só existem nesta fonte.
- **CNE** (definitivo, 2017 e 2021): os mesmos valores ao nível a que o órgão é eleito (CM e AM por
  concelho, AF por freguesia), mandatos por lista e nomes dos eleitos. O mapa não publica o total de
  mandatos de cada órgão, só os mandatos por lista.
- A linha apresentada por omissão é a definitiva; a provisória fica guardada ao lado (ADR 0004).
- O território de cada ato vem da lista do INE da data seguinte ao ato (ADR 0008). Os territórios
  que uma fonte dá e essa lista não tem ficam listados no relatório do ato.

**Legenda**

- Fonte: **SG** = folha de cálculo do SGMAI; **MAI** = microsítio do SGMAI; **CNE** = mapa oficial ou
  folha de cálculo da CNE.
- Verificação: **V** = ficheiro aberto e conteúdo confirmado; **L** = ligação confirmada, conteúdo
  por abrir; **N** = não verificado.
- Apuramento: os ficheiros SG abertos dizem «Escrutínio provisório»; o definitivo é o mapa da CNE.
- Viabilidade: **fácil** (folha de cálculo ou JSON), **analisador** (PDF com texto, HTML ou texto de
  largura fixa), **OCR** (digitalização), **sem fonte**.

## Assembleia Constituinte e Assembleia da República

| Ato | Data | Resultados (grão mais fino) | Definitivo | Eleitos | Candidatos | Viabilidade |
|---|---|---|---|---|---|---|
| Constituinte | 1975-04-25 | SG, freguesia — **carregado**; emigração, Macau e Moçambique só no mapa | CNE, PDF digitalizado com OCR fraco (V) | nomes no mapa | sem fonte | analisador; OCR para nomes e círculos fora do território |
| AR | 1976-04-25 | SG, freguesia — **carregado** | CNE: quadro por círculo — **carregado** e mapa só imagem (V) | deputados, transcritos do mapa da CNE — **carregado** (ADR 0032) | sem fonte | analisador |
| AR | 1979-12-02, 1980-10-05, 1983-04-25 | SG, freguesia — **carregado** | CNE: quadro por círculo — **carregado** e mapa só imagem (V) | deputados, transcritos do mapa da CNE — **carregado** (ADR 0032) | sem fonte | analisador |
| AR | 1985-10-06 | SG, freguesia — **carregado** | CNE: quadro por círculo — **carregado**; mapa só imagem (V) | deputados, transcritos do mapa da CNE — **carregado** (ADR 0032) | sem fonte | analisador |
| AR | 1987-07-19 | SG, freguesia — **carregado** | CNE: quadro por círculo — **carregado**; mapa só imagem (V) | deputados, transcritos do mapa da CNE — **carregado** (ADR 0032) | sem fonte | analisador |
| AR | 1991-10-06 | SG, freguesia, só território nacional — **carregado** | CNE: quadro por círculo — **carregado** e mapa só imagem (V) | deputados, transcritos do mapa da CNE — **carregado** (ADR 0032) | sem fonte | analisador |
| AR | 1995-10-01 | SG, freguesia — **carregado**; emigração por país e consulado, de ficheiro próprio — **carregado** | CNE: quadro por círculo — **carregado** | deputados, transcritos do mapa da CNE — **carregado** (ADR 0032) | sem fonte | analisador |
| AR | 1999-10-10 | SG, freguesia — **carregado**; emigração por país e consulado, de ficheiro próprio — **carregado** (as folhas por mesa não foram lidas) | CNE: quadro por círculo — **carregado** | mapa da CNE — **carregado** (ADR 0029); `.doc` de eleitos no SGMAI (L) | lista em `.doc` (L) | analisador |
| AR | 2002-03-17, 2005-02-20 | SG, freguesia — **carregado**; emigração por país e consulado, de ficheiro próprio — **carregado** | CNE: quadro por círculo — **carregado** | mapa da CNE — **carregado** (ADR 0029) | 2002: PDF (L); listas dos dois círculos da emigração, das folhas «Candidatos» do ficheiro da emigração — **carregado** | analisador |
| AR | 2009-09-27 | SG, freguesia, país e consulado — **carregado**; MAI JSON | CNE: quadro por círculo — **carregado** | mapa da CNE — **carregado** (ADR 0029) | sem ficheiros no sítio (404) | fácil |
| AR | 2011-06-05 | SG, freguesia, país e consulado — **carregado**; MAI JSON (V) | CNE: quadro por círculo — **carregado** | mapa da CNE — **carregado** (ADR 0029) | sem ficheiros no sítio (404) | fácil |
| AR | 2015-10-04 | SG, freguesia, país e consulado — **carregado**; MAI JSON (V) | CNE: quadro por círculo — **carregado** | mapa da CNE — **carregado** (ADR 0029); o sítio não os nomeia | MAI JSON, listas completas — **carregado** | fácil |
| AR | 2019-10-06 | SG, freguesia, país e consulado — **carregado**; MAI JSON (V) | CNE: quadro por círculo — **carregado** | mapa da CNE — **carregado** (ADR 0029); o sítio não os nomeia | MAI JSON, listas completas — **carregado** | fácil |
| AR | 2022-01-30 | SG, freguesia, país e consulado — **carregado**; repetição do círculo da Europa, de ficheiro próprio — **carregado**; MAI JSON | CNE: quadro por círculo — **carregado** | MAI JSON — **carregado**; mapa (L) | MAI JSON, listas completas — **carregado**; PDF por círculo (L) | fácil |
| AR | 2024-03-10 | SG, freguesia, país e consulado — **carregado**; MAI JSON | CNE: quadro por círculo — **carregado** | MAI JSON — **carregado**; mapa (L) | MAI JSON, listas completas — **carregado**; PDF por círculo (L) | fácil |
| AR | 2025-05-18 | SG, freguesia, país e consulado — **carregado**; MAI JSON (V) | CNE: quadro por círculo — **carregado** | MAI JSON — **carregado**; mapa | MAI JSON, listas completas — **carregado** | fácil |

## Presidência da República

| Data | Resultados (grão mais fino) | Definitivo | Viabilidade |
|---|---|---|---|
| 1976-06-27 | SG, freguesia — **carregado** (com Macau) | total nacional e candidato eleito, transcritos do mapa da CNE — **carregado** (ADR 0031) | fácil |
| 1980-12-07 | SG, freguesia — **carregado** | total nacional e candidato eleito, transcritos do mapa da CNE — **carregado** (ADR 0031) | fácil |
| 1986-01-26 (1.ª volta), 1986-02-16 (2.ª volta) | SG, freguesia, um ficheiro por volta — **carregado** | total nacional e, na segunda volta, candidato eleito, transcritos do mapa da CNE — **carregado** (ADR 0031) | fácil |
| 1991-01-13 | SG, freguesia — **carregado** | total nacional e candidato eleito, transcritos do mapa da CNE — **carregado** (ADR 0031) | fácil |
| 1996-01-14 | SG, freguesia — **carregado** | total nacional e candidato eleito, do mapa da CNE — **carregado** (ADR 0029) | fácil |
| 2001-01-14 | SG, freguesia, sem consulados — **carregado** | total nacional e candidato eleito, do mapa da CNE — **carregado** (ADR 0029) | fácil; o mapa não separa o estrangeiro |
| 2006-01-22, 2011-01-23, 2016-01-24 | SG, freguesia; país e consulado desde 2011 — **carregado**; MAI | total nacional e candidato eleito, do mapa da CNE — **carregado** (ADR 0029) | fácil |
| 2021-01-24 | SG, freguesia, país e consulado — **carregado**; MAI JSON (V) | total nacional e candidato eleito, do mapa da CNE — **carregado** (ADR 0029) | fácil |
| 2026-01-18 (1.ª volta) | SG, freguesia, país e consulado — **carregado**; MAI JSON | total nacional, do mapa da CNE — **carregado** (ADR 0029); não houve eleito | fácil |
| 2026-02-08 (2.ª volta) | SG, freguesia, país e consulado — **carregado**; MAI JSON | total nacional e candidato eleito, do mapa da CNE — **carregado** (ADR 0029) | fácil |

Os candidatos são as colunas dos próprios resultados. Por confirmar: adiamento local da 2.ª volta de
2026 (N).

## Parlamento Europeu

| Data | Resultados (grão mais fino) | Definitivo | Eleitos | Viabilidade |
|---|---|---|---|---|
| 1987-07-19 | SG, freguesia, texto de largura fixa, sem estrangeiro — **carregado** | CNE, digitalização com texto ruidoso (V) | relação da CNE — **carregado** (ADR 0029) | analisador |
| 1989-06-18, 1994-06-12 | SG, freguesia, texto de largura fixa, sem estrangeiro — **carregado** | CNE, digitalização com texto ruidoso (V) | relação da CNE — **carregado** (ADR 0029) | analisador |
| 1999-06-13 | SG, freguesia, texto de largura fixa, sem estrangeiro nem mandatos por lista — **carregado** | total nacional, do mapa da CNE, e por distrito, região e estrangeiro — **carregado** (ADR 0029) | relação da CNE — **carregado** (ADR 0029) | analisador |
| 2004-06-13 | SG, freguesia, sem estrangeiro nem mandatos — **carregado** | total nacional, do mapa da CNE, e por distrito, região e estrangeiro — **carregado** (ADR 0029) | mapa da CNE — **carregado** (ADR 0029); listas em texto e PDF (L) | analisador |
| 2009-06-07, 2014-05-25 | SG, freguesia, país e consulado — **carregado**; MAI | total nacional, do mapa da CNE, e por distrito, região e estrangeiro — **carregado** (ADR 0029) | mapa da CNE — **carregado** (ADR 0029); sem ficheiros de candidatos no sítio (404) | fácil |
| 2019-05-26 | SG, freguesia, país e consulado — **carregado** | total nacional, do mapa da CNE, e por distrito, região e estrangeiro — **carregado** (ADR 0029) | MAI JSON, lista completa e eleitos — **carregado**; lista em PDF (L) | fácil |
| 2024-06-09 | SG, freguesia, país e consulado — **carregado**; MAI JSON | total nacional, do mapa da CNE, e por distrito, região e estrangeiro — **carregado** (ADR 0029) | MAI JSON, lista completa e eleitos — **carregado**; lista em PDF (L) | fácil |

## Autarquias locais

Três órgãos em cada ato: câmara municipal (CM), assembleia municipal (AM) e assembleia de freguesia
(AF). Os resultados dos 14 atos e dos três órgãos existem em SG, ao concelho e à freguesia (42
ficheiros, **todos abertos e carregados**).

| Data | Definitivo (CNE) | Eleitos | Candidatos | Viabilidade |
|---|---|---|---|---|
| 1976-12-12, 1979-12-16, 1982-12-12, 1985-12-15 | **não existe**: a CNE declara que não houve publicação no Diário da República | só presidentes de câmara, em PDF da CNE (**carregados**, ADR 0027) | sem fonte | fácil; só apuramento provisório |
| 1989-12-17 | mapa digitalizado, 186 páginas, sem texto (V) | presidentes de câmara (**carregados**, ADR 0027); o mapa omite os eleitos | sem fonte | fácil em SG; OCR para o mapa |
| 1993-12-12 | mapa em três partes, só imagem (V) | presidentes de câmara (**carregados**, ADR 0027); relação de eleitos parcial (L) | sem fonte | fácil em SG; OCR para o mapa |
| 1997-12-14 | mapa só imagem, 37 MB (V) | presidentes de câmara (**carregados**, ADR 0027) | sem fonte | fácil em SG; OCR para o mapa |
| 2001-12-16 | mapa em PDF, 722 páginas (V): o texto sai em códigos de glifo e cada linha cola o nome à guia que o separa da sigla — **por ler** (ADR 0022) | presidentes de câmara (**carregados**, ADR 0027); três órgãos no mapa | sem fonte | fácil em SG; o mapa pede leitura por desenho |
| 2005-10-09 | mapa em PDF com texto, 732 páginas (V): resultados dos três órgãos, lidos pela posição na página — **carregado** (ADR 0026) | **todos os órgãos**, no mapa (V) — **carregado** (ADR 0022) | sem fonte | fácil em SG; territórios ligados pelo nome |
| 2009-10-11 | folha de cálculo, freguesia, três órgãos (V) | mapa em PDF, 1 064 páginas (V): **resultados e eleitos dos três órgãos carregados**, lidos pela posição na página (ADR 0023, ADR 0026); retificação com Oeiras e Sintra — **carregada** (ADR 0028); 7 blocos de eleitos por ler | sem ficheiros no sítio (404 no endereço de 2017) | fácil em SG; territórios ligados pelo nome e, dentro do concelho, pelo código impresso |
| 2013-09-29 | ZIP com folhas de cálculo (V) — **carregado**; PDF de 553 páginas (V) | três órgãos (V) — **carregado** | sem ficheiros no sítio (404 no endereço de 2017) | fácil |
| 2017-10-01 | ZIP com folhas de cálculo (V) — **carregado** | três órgãos (V) — **carregado** | MAI JSON: primeiro de cada lista à câmara — **carregado**; AM e AF sem ficheiros | fácil |
| 2021-09-26 | ZIP com folhas de cálculo (V) — **carregado** | três órgãos (V) — **carregado** | MAI JSON: primeiro de cada lista à câmara — **carregado**; AM e AF sem ficheiros | fácil |
| 2025-10-12 | ZIP com folhas de cálculo (V) — **carregado** | três órgãos (V) — **carregado** | MAI JSON: primeiro de cada lista à câmara — **carregado**; AM e AF sem ficheiros | fácil |

Notas:

- As ilhas estão nas fontes em todos os anos. O SGMAI usa os códigos dos distritos de 1970 (19–22)
  até 2005 e os do INE (31–32, 41–49) desde 2009; a tradução faz-se pela lista do INE (ADR 0008).
- Freguesias com plenário de cidadãos eleitores não elegem AF; a fonte assinala-as numa coluna de
  mensagem.
- Eleições intercalares: a CNE lista um mapa por ato desde 2002. Antes de 2002 não foi encontrada
  fonte.
- O presidente da câmara e o presidente da junta são um **campo derivado pelo projeto**
  ([ADR 0021](adr/0021-presidentes-como-campo-derivado.md)): o primeiro eleito da lista mais votada,
  a partir do mapa oficial da CNE, que dá os votos e os eleitos de cada lista. Só existe nas
  autárquicas de 2005, 2009, 2013, 2017, 2021 e 2025 (tabela `cargo_derivado`: 1 831 presidentes de
  câmara e 20 601 de junta). Não se deriva onde há empate, onde a fonte não nomeia o primeiro eleito da lista
  mais votada ou não dá os votos (49 territórios, contados em cada relatório) nem nas freguesias
  com plenário. Não diz quem tomou posse. De 1976 a 2001 não há fonte carregada com os eleitos pela ordem da lista.
- Os presidentes de câmara de 1976 a 2005 estão também como a CNE os publica, numa relação por
  concelho (tabela `cargo_publicado`, 2 750 linhas,
  [ADR 0027](adr/0027-presidentes-de-camara-publicados-pela-cne.md)): nome e sigla, muitas vezes com o
  nome abreviado, sem votos nem posição na lista. Em 1979 a lista publicada difere da mais votada em
  dez concelhos, e a relação dá o mesmo nome a dois (Alfândega da Fé e Vila Nova de Foz Côa); em 2005
  o nome difere do derivado em dois.

## Assembleias Legislativas das Regiões Autónomas

| Região | Atos | Resultados (grão mais fino) | Eleitos | Viabilidade |
|---|---|---|---|---|
| Açores | 1976, 1980, 1984, 1988, 1992 | CNE `res_alr.pdf`, por círculo (ilha), só listas com mandatos — **carregado** | nomes em `res_alr.pdf`, por região — **carregado** | mapas digitalizados só em imagem, por ler; **freguesia: sem fonte** |
| Açores | 1996, 2000, 2004, 2008, 2012, 2016, 2020 | CNE, mapa oficial por círculo (ilha e, desde 2008, compensação) — **carregado** | no mapa, por círculo — **carregado** | **freguesia: sem fonte encontrada** |
| Açores | 2024-02-04 | SG, freguesia, ilhas e círculo de compensação — **carregado**; MAI JSON | MAI JSON, listas completas e eleitos — **carregado**; mapa com texto (V) | fácil |
| Madeira | 1976, 1980, 1984, 1988, 1992 | CNE `res_alr.pdf`, por concelho, que era o círculo, só listas com mandatos — **carregado** | nomes em `res_alr.pdf`, por região — **carregado** | mapas digitalizados só em imagem, por ler; **freguesia: sem fonte** |
| Madeira | 1996, 2000, 2004 | CNE, mapa oficial por concelho — **carregado** | no mapa, por concelho — **carregado** | **freguesia: sem fonte encontrada** |
| Madeira | 2007-05-06 | SG, freguesia — **carregado** | mapas (L) | analisador |
| Madeira | 2011, 2015, 2019, 2023, 2024, 2025 | SG, freguesia — **carregado**; MAI | MAI JSON: listas completas de 2019 a 2025 e eleitos de 2023 a 2025 — **carregado**; 2011 e 2015 sem ficheiros (404); mapas (L) | fácil |

Carregados em 2026-12-25 os vinte atos sem folhas do SGMAI ([ADR 0014](adr/0014-regionais-dos-mapas-e-do-livro-da-cne.md)), todos com apuramento
definitivo, sem provisório, e só até ao círculo:

| Ato | Fonte | Círculos | Avisos | Relatório |
|---|---|---|---|---|
| Regionais dos Açores 1976-06-27 | livro da CNE | 9 ilhas | 1 | [alraa-1976-06-27](quality/alraa-1976-06-27.md) |
| Regionais dos Açores 1980-10-05 | livro da CNE | 9 ilhas | 11 | [alraa-1980-10-05](quality/alraa-1980-10-05.md) |
| Regionais dos Açores 1984-10-14 | livro da CNE | 9 ilhas | 11 | [alraa-1984-10-14](quality/alraa-1984-10-14.md) |
| Regionais dos Açores 1988-10-09 | livro da CNE | 9 ilhas | 6 | [alraa-1988-10-09](quality/alraa-1988-10-09.md) |
| Regionais dos Açores 1992-10-11 | livro da CNE | 9 ilhas | 11 | [alraa-1992-10-11](quality/alraa-1992-10-11.md) |
| Regionais dos Açores 1996-10-13 | mapa oficial | 9 ilhas | 6 | [alraa-1996-10-13](quality/alraa-1996-10-13.md) |
| Regionais dos Açores 2000-10-15 | mapa oficial | 9 ilhas | 4 | [alraa-2000-10-15](quality/alraa-2000-10-15.md) |
| Regionais dos Açores 2004-10-17 | mapa oficial | 9 ilhas | 18 | [alraa-2004-10-17](quality/alraa-2004-10-17.md) |
| Regionais dos Açores 2008-10-19 | mapa oficial | 9 ilhas e círculo de compensação | 2 | [alraa-2008-10-19](quality/alraa-2008-10-19.md) |
| Regionais dos Açores 2012-10-14 | mapa oficial | 9 ilhas e círculo de compensação | 0 | [alraa-2012-10-14](quality/alraa-2012-10-14.md) |
| Regionais dos Açores 2016-10-16 | mapa oficial | 9 ilhas e círculo de compensação | 0 | [alraa-2016-10-16](quality/alraa-2016-10-16.md) |
| Regionais dos Açores 2020-10-25 | mapa oficial | 9 ilhas e círculo de compensação | 0 | [alraa-2020-10-25](quality/alraa-2020-10-25.md) |
| Regionais da Madeira 1976-06-27 | livro da CNE | 11 concelhos | 3 | [alram-1976-06-27](quality/alram-1976-06-27.md) |
| Regionais da Madeira 1980-10-05 | livro da CNE | 11 concelhos | 13 | [alram-1980-10-05](quality/alram-1980-10-05.md) |
| Regionais da Madeira 1984-10-14 | livro da CNE | 11 concelhos | 13 | [alram-1984-10-14](quality/alram-1984-10-14.md) |
| Regionais da Madeira 1988-10-09 | livro da CNE | 11 concelhos | 4 | [alram-1988-10-09](quality/alram-1988-10-09.md) |
| Regionais da Madeira 1992-10-11 | livro da CNE | 11 concelhos | 3 | [alram-1992-10-11](quality/alram-1992-10-11.md) |
| Regionais da Madeira 1996-10-13 | mapa oficial | 11 concelhos | 2 | [alram-1996-10-13](quality/alram-1996-10-13.md) |
| Regionais da Madeira 2000-10-15 | mapa oficial | 11 concelhos | 1 | [alram-2000-10-15](quality/alram-2000-10-15.md) |
| Regionais da Madeira 2004-10-17 | mapa oficial | 11 concelhos | 2 | [alram-2004-10-17](quality/alram-2004-10-17.md) |

Nestes vinte atos:

- de 1996 em diante a fonte é o mapa oficial (PDF com texto): total da região, uma linha por
  círculo e, nos Açores desde 2008, o círculo de compensação, com mandatos e sem votos. Os mandatos
  são iguais ao método de Hondt em todos os círculos (por concelho na Madeira, por ilha nos Açores);
- de 1976 a 1992 a fonte é o livro da CNE (`res_alr.pdf`), que **só dá as listas que elegeram em
  algum ato e círculo**: os votos das restantes não constam e a soma fica abaixo dos votantes
  (avisos `soma-votos`). Usa uma sigla por força política para os seis atos; dá brancos e nulos
  juntos em 1976; não imprime o total de mandatos de cada círculo. Os mapas oficiais destes anos
  são digitalizações só em imagem: ficam listados como fonte de cada ato, sem linhas (aviso
  `fonte-por-ler`);
- a coluna de 1996 do livro é igual aos mapas oficiais de 1996 nas duas regiões (41 de 41 células
  de listas nos Açores, 64 de 64 na Madeira); não é carregada;
- os nomes dos 1 049 deputados eleitos foram carregados em 2026-12-28 ([ADR 0025](adr/0025-deputados-regionais-dos-mapas-e-do-livro.md)): por ilha, concelho e
  círculo de compensação de 1996 em diante, e só por região de 1976 a 1992, porque o livro não diz o
  círculo de cada eleito. Em todas as listas há tantos nomes como eleitos impressos. Os avisos
  `eleitos-mandatos` são de listas cuja sigla o mapa escreve de duas formas.

Datas completas: Açores 1976-06-27, 1980-10-05, 1984-10-14, 1988-10-09, 1992-10-11, 1996-10-13,
2000-10-15, 2004-10-17, 2008-10-19, 2012-10-14, 2016-10-16, 2020-10-25, 2024-02-04. Madeira nas
mesmas datas até 2004 e depois 2007-05-06, 2011-10-09, 2015-03-29, 2019-09-22, 2023-09-24,
2024-05-26, 2025-03-23.

## Referendos nacionais

Carregados os três ([ADR 0012](adr/0012-paginas-pdf-e-referendos.md)). As opções são «Sim» e «Não»,
sem mandatos.

| Ato | Definitivo (CNE) | Provisório (MAI) | Concelhos | Freguesias | Avisos | Relatório |
|---|---|---|---|---|---|---|
| Referendo 1998-06-28 (interrupção voluntária da gravidez) | Mapa Oficial n.º 2/98: total nacional | não existe em formato legível | — | — | 0 | [ref-1998-06-28](quality/ref-1998-06-28.md) |
| Referendo 1998-11-08 (regionalização) | Mapa Oficial n.º 4/98: total nacional da pergunta de alcance nacional | não existe em formato legível | — | — | 0 | [ref-1998-11-08](quality/ref-1998-11-08.md) |
| Referendo 2007-02-11 (interrupção voluntária da gravidez) | Mapa Oficial n.º 1/2007: total nacional | sítio de resultados: país, regiões, distritos, concelhos e freguesias | 308 | 4 260 | 0 | [ref-2007-02-11](quality/ref-2007-02-11.md) |

- Os mapas oficiais são PDF com texto, de uma só linha de resultados (inscritos, votantes, brancos,
  nulos, «Sim», «Não»). Nos três, brancos + nulos + respostas = votantes.
- O referendo de 2007 vem das 4 589 páginas de comparação do sítio de resultados do MAI, guardadas
  num único arquivo. Em 2007 o provisório nacional (8 832 990 inscritos, 3 851 613 votantes) difere
  do definitivo (8 814 016 e 3 840 176); os dois ficam lado a lado em `resultado_fonte`, e o
  relatório lista a diferença.
- As páginas de 2007 trazem uma coluna com o referendo de junho de 1998, recalculada pelo sítio
  sobre as freguesias de 2007. Não é o resultado de 1998 e não é carregada.

## Lacunas conhecidas

| Lacuna | Situação |
|---|---|
| Resultado definitivo das autárquicas de 1976 a 1985 | Não existe mapa oficial; fica só o apuramento provisório do SGMAI |
| Vereadores e membros de AM e AF, 1976 a 1989 | Nenhuma fonte encontrada |
| Listas completas de candidatos às autarquias | Nenhuma publicação nacional encontrada. Os sítios do SGMAI de 2017, 2021 e 2025 só dão o primeiro nome de cada lista à câmara; os de 2009 e 2013 não têm ficheiros de candidatos |
| Deputados eleitos em 1975 | O mapa oficial é uma digitalização com um texto que troca letras; não são carregados |
| Quatro deputados eleitos entre 1976 e 1985 | Ficaram em dúvida na transcrição e não estão carregados: 1976, Leiria e Lisboa, um da lista do PPD em cada; 1983, Porto, um do PPD/PSD; 1985, Lisboa, um do PPD/PSD. O motivo de cada um está em `data/transcricoes/` ([ADR 0032](adr/0032-deputados-transcritos-dos-mapas.md)) |
| Grafia dos deputados de 1976 a 1995 | Os 1 969 nomes são transcrição de uma imagem feita pelo projeto e estão como o mapa os imprime, mesmo onde parece gralha, salvo quatro (dois de 1976 e dois de 1995) que uma declaração do Diário da República corrigiu |
| Deputados eleitos em 2019 na Madeira | O sítio do SGMAI não os distingue nas listas |
| Total definitivo das europeias de 1987, 1989 e 1994 | Os mapas são imagem ou têm texto que não se lê com segurança ([ADR 0030](adr/0030-estudo-das-digitalizacoes.md)) |
| Voto no estrangeiro por país nas presidenciais até 2006 e nas europeias até 2004 | Os mapas oficiais só dão o total nacional; nas europeias de 1999 e 2004 a ata do apuramento geral dá o total do estrangeiro, carregado |
| Total definitivo abaixo do provisório | Nas presidenciais de 1976, 1996 e 2001 o mapa oficial conta menos votantes do que a folha do SGMAI dá só para o país; ficam os dois valores, sem correção |
| Declaração de retificação das legislativas de 2005 | Só corrige resultados do círculo de Évora e é uma imagem; não é carregada. Os resultados vêm do quadro da CNE |
| Candidatos às europeias de 2009 e 2014, às legislativas de 2009 e 2011 e à Madeira de 2015 | Os sítios do SGMAI não têm ficheiros de candidatos (404) |
| Candidatos às legislativas antes de 1999 e às europeias antes de 2004 | Nenhuma fonte encontrada |
| Mapas com limites anteriores a 2024 | Só as edições de 2024 e 2025 da CAOP estão carregadas. Um ato é desenhado onde tem os mesmos códigos e nomes de uma delas: freguesias inteiras de 2013 em diante, concelhos desde 1999, ilhas dos Açores desde 1992; o resto fica sem mapa ([quality/mapas.md](quality/mapas.md), [ADR 0017](adr/0017-mapas-com-a-caop.md)) |
| Regionais dos Açores 1976–2020 abaixo do círculo | Sem ficheiro oficial; o portal regional devolveu um desafio anti-robô e não foi contornado |
| Regionais da Madeira 1976–2004 abaixo do concelho | Sem ficheiro oficial encontrado |
| Referendos de 1998 abaixo do país | Os mapas oficiais só têm o total nacional; o SGMAI não publica folhas dos referendos. A coluna «1998» do sítio de 2007 é um recálculo sobre as freguesias de 2007, não o resultado de 1998 |
| Pergunta de alcance regional do referendo de 8 de novembro de 1998 | O Mapa Oficial n.º 4/98 dá-a por cada uma das oito regiões propostas, que não são territórios do conjunto de dados; não é carregada (ADR 0012). A retificação citada no inventário (Declaração n.º 1/99) não está no ficheiro da CNE |
| Definitivo do referendo de 2007 abaixo do país | O PDF por distrito da CNE é só imagem; fica o provisório do MAI |
| Listas sem mandatos nas regionais de 1976 a 1992 | O livro da CNE só dá as listas que elegeram em algum ato e círculo; os votos das outras só constam dos mapas oficiais, que são digitalizações só em imagem e não foram lidas. A soma dos votos fica abaixo dos votantes em 2 a 12 linhas por ato |
| Brancos e nulos das regionais de 1976 | O livro dá-os juntos; as linhas ficam sem brancos e sem nulos, e o valor conjunto fica em nota da fonte |
| Siglas das regionais de 1976 a 1992 | O livro usa uma sigla por força política para os seis atos, que pode não ser a do ato; fica como está impressa, com nota |
| Siglas por classificar | 55 siglas de autárquicas (uma em 2001, 40 em 2017, oito em 2021, seis em 2025) que só as folhas do SGMAI escrevem assim: nenhuma fonte diz o tipo da lista e não são de partidos registados. Ficam sem tipo ([ADR 0033](adr/0033-siglas-normalizadas.md)) |
| Partidos da União Democrática (UD), autárquicas de 1982 | A CNE só diz que apresentou contas com a AD; a composição fica vazia |
| Composição da AD nas autárquicas de 1979 e 1982 | A CNE dá os três partidos da coligação (PPD/PSD, CDS e PPM) e a duração até 1983, sem separar as eleições locais; aplica-se essa composição |
| Total de mandatos por círculo nas regionais de 1976 a 1992 e de 2020 | O livro e o mapa de 2020 não o imprimem; ficam os mandatos por lista |
| Mandatos do CDS-PP em São Vicente (Madeira, 1976 a 1992) | A linha de mandatos do livro tem menos células do que atos e não diz a que ato pertence cada uma; ficam por preencher |
| Totais do livro que não fecham | Açores 1980 (votos de uma lista: 68 960 no total, 68 980 nas ilhas), Açores 1984 (votantes e brancos), Madeira 1980 (nulos), Madeira 1992 (inscritos); listados nos relatórios onde a regra os compara, sem correção |
| Mandatos da Madeira em 1976 | Duas linhas do livro diferem do método de Hondt (Câmara de Lobos e Funchal); listadas, sem correção |
| Mapa dos Açores de 2008 | A linha de São Miguel e o total somam um voto a mais do que os votantes; publicado como está |
| Mapa da Madeira de 2000 | Na Ribeira Brava o mapa imprime 3 votos numa lista com 2,74 %; a soma dos concelhos dessa lista (6 023) difere do total (6 210); publicado como está |
| Cabeçalho das páginas da Madeira no livro | As páginas dos concelhos dizem «AÇORES»; pertencem à Madeira pela ordem do livro, com nota da fonte |
| Círculo de cada deputado regional de 1976 a 1992 | O livro da CNE dá os eleitos por lista e para toda a região; ficam ligados à região |
| Total de eleitos dos Açores em 1980 | O livro imprime 44; os números das listas e os nomes somam 43. Fica o que está nas listas, com nota da fonte |
| Votos da emigração por país antes de 1995 | Só totais por círculo nos quadros da CNE |
| Intercalares locais antes de 2002 | Sem fonte encontrada |
| Câmara e assembleia municipal por freguesia | Só no apuramento provisório do SGMAI; o mapa da CNE dá estes órgãos ao concelho |
| Freguesia da Amadora em 1976 | O SGMAI dá-a (código 111001, concelho de Oeiras); nenhuma lista do INE a tem. Fica definida pela fonte (`SG111001`) |
| Distritos insulares em 1976 | O SGMAI agrega as ilhas pelos quatro distritos extintos nesse ano, que o INE não lista; ficam definidos pela fonte. As regiões autónomas só têm total a partir de 1979 |
| Água de Pena em 1982 e 1985 | O SGMAI põe-na no concelho de Santa Cruz; o INE, em Machico. Fica definida pela fonte (`SG220901`) |
| Freguesias de Vizela, Trofa e Odivelas em 1993 e 1997 | Pertenciam a outros concelhos; ligadas à lista do INE de 1991, não à de 2001 (26 freguesias por ato) |
| Listas sem nome nas autárquicas de 2025 | O SGMAI atribui votos a uma lista sem sigla em 14 linhas (Marinha Grande, Barcelos, Esposende); ficam com a sigla vazia |
| Somas que não fecham no SGMAI | 1976: seis linhas em que brancos + nulos + listas ≠ votantes; 2001: treze totais diferentes da soma das partes; 1997 e 2005: uma linha cada. Listadas, sem correção |
| Emigração nas legislativas de 1975 a 1991 | As folhas do SGMAI só têm o território nacional; de 1976 a 1991 os dois círculos de fora vêm do quadro da CNE, carregado; os de 1975 só constam do mapa, que não foi lido |
| Emigração nas legislativas de 1995 a 2005 por mesa de voto | Os ficheiros do SGMAI têm folhas por mesa (1999 a 2005) e de cadernos eleitorais; não foram lidas: o modelo não desce abaixo do consulado |
| Data na folha da emigração de 1995 | A folha não imprime data nem ano; a ligação ao ato vem do endereço e da soma de controlo no manifesto. No ficheiro de 1999 as folhas dos continentes têm «2002» no título; lidas depois de conferidas com a folha `TOTAL`, com nota na fonte |
| Candidatos dos círculos da emigração em 2002 e 2005 | Resolvida: as folhas «Candidatos» dos ficheiros da emigração estão lidas (76 nomes em 2002, 68 em 2005, efetivos e suplentes de cada lista; [ADR 0018](adr/0018-emigracao-1995-2005-e-votacao-repetida.md), adenda). As folhas não dizem quem foi eleito, e escrevem algumas siglas de outra forma que os resultados («BE» e «B.E.», «P.N.R.» e «PNR»): o relatório de qualidade lista-as. As listas dos círculos do território nacional desses atos continuam sem fonte legível |
| Territórios de janeiro de 2022 que a votação repetida não tem | Barcelona, Madrid, «Restantes Postos Consulares da Espanha», Países Baixos e Haia: o ficheiro de março junta-os noutras linhas. Ficam só em `resultado_fonte`, listados em `fonte-substituida` |
| Estrangeiro nas presidenciais de 1976 a 2006 | Não está nas folhas do SGMAI. Os mapas da CNE incluem-no no total nacional, sem o separar |
| Vencedor das presidenciais | As folhas não dizem quem foi eleito; não é calculado. Vem do mapa da CNE, que o escreve ([ADR 0029](adr/0029-mapas-nacionais-da-cne.md), [ADR 0031](adr/0031-totais-transcritos-das-presidenciais.md)) |
| Estrangeiro nas europeias de 1987, 1989 e 1994 | Não está nos ficheiros de texto do SGMAI, e os mapas da CNE desses anos não se leem com segurança |
| Macau nas presidenciais de 1976 | A folha conta-o como concelho do distrito de Lisboa (código 119900), com a nota «contém os resultados de Macau»; nenhuma lista do INE o tem. Fica definido pela fonte (`SG119900`) |
| Linhas repetidas na 1.ª volta de 1986 | A folha das freguesias imprime «Amadora» (111001) com os valores do concelho de Oeiras e «Chaves» (170308) com os de Cela; a da 2.ª volta não as tem. Carregadas como estão; a soma das freguesias de Oeiras e de Chaves fica listada (`soma-filhos`) |
| Territórios do estrangeiro entre atos | Continentes, países e consulados são definidos pela fonte (`SG-E…`) e os códigos mudam de ato para ato: não há correspondência entre atos |
| Continente de cada país nas legislativas desde 2015 | Os códigos dos países não apontam para «Europa» e «Fora da Europa»; os países ficam debaixo de «Estrangeiro» |
| Soma dos países nas legislativas de 2019 | A linha «Estrangeiro» tem 1 466 754 inscritos e os países somam 1 454 476; listada, sem correção |
| Total nacional com o nome do total global (legislativas de 2015) | As folhas de distritos, concelhos e freguesias fecham com uma linha «Resultados Globais» que repete o território nacional; é reconhecida pelos valores e anotada em `fonte_nota` |
| Códigos de concelho sem o último zero (legislativas de 2015) | A folha dos concelhos imprime cinco caracteres («01010»); o zero final é reposto, por a folha conservar os zeros iniciais |
| Total fora das colunas (europeias de 2014) | A linha «Território Nacional» da folha dos concelhos está deslocada uma coluna; não é lida e fica anotada (o mesmo total vem nas outras folhas) |
| Voto eletrónico em Évora (europeias de 2019) | O distrito tem 47 262 votantes e os concelhos somam 31 527: a fonte diz que as linhas abaixo do distrito não incluem as mesas de voto eletrónico |
| Mais votantes do que inscritos (europeias de 2024) | 21 territórios, por causa do voto em mobilidade; publicados como estão e listados (`votantes-inscritos`) |
| Freguesias sem votação | Nas legislativas de 2005 (Souto) e de 2011 (Cabril, Lajeosa) a fonte imprime um texto ou um traço em vez dos valores; a linha fica sem valores e com a nota da fonte |
| Círculo de compensação dos Açores (desde 2008) | Tem mandatos e não tem votos próprios; não é comparado com o método de Hondt |
| Regionais da Madeira de 2007 | Os concelhos vêm com o código do antigo distrito do Funchal (22); traduzidos pela lista do INE |
| Círculos dos Açores em 1975 e 1976 | Eram três (Angra do Heroísmo, Horta, Ponta Delgada); as folhas do SGMAI só dão o total da região, com os mandatos somados. Os mandatos por círculo de 1976 estão no quadro da CNE; os de 1975 só constam do mapa, que não foi lido |
| Total de mandatos nas folhas das legislativas | A linha nacional imprime 250 (1975, 1979–1983), 263 (1976), 246 (1985, 1987) ou 226 (1991–1999): umas vezes com os quatro mandatos da emigração, outras sem. Publicado como está; a diferença para a soma das listas fica listada (`soma-mandatos`) |
| Freguesias com votos contados noutra (1975, 1976) | 39 freguesias em 1975 e 25 em 1976 têm a nota «resultados acumulados numa outra» e nenhum valor; a folha não diz em qual |
| Freguesias de Vizela nas legislativas de 1995 | O SGMAI usa nomes que nenhuma lista do INE tem («Caldas de Vizela (S. João)»); ficam definidas pela fonte |
| Mandatos atribuídos sem votos em listas | Em assembleias de freguesia sem listas, as folhas das autárquicas imprimem o total de mandatos e nenhum por lista (19 freguesias em 1976, 11 em 2009, 1 em 2021); a diferença propaga-se aos totais e fica listada |
| Total de mandatos de cada órgão no mapa da CNE (2013 a 2025) | Não é publicado; ficam os mandatos por lista e o campo `mandatos` da linha definitiva fica vazio |
| Assembleia de freguesia do Corvo | Não existe: o concelho não tem órgãos de freguesia; fica a linha do SGMAI com essa mensagem |
| Freguesias com plenário de cidadãos eleitores | Sem votação: só inscritos. O mapa de 2021 nomeia os eleitos em plenário (22 freguesias); o de 2017 não |
| Eleitos em contradição com os mandatos do próprio mapa da CNE | 40 listas em 2017 e 271 em 2021, quase sempre por a sigla diferir entre tabelas do mapa; listadas nos relatórios de qualidade, sem correção |
| Notas da fonte no lugar de nomes | O mapa III de 2017 e o de 2021 acabam com uma legenda, que não é um eleito: fica nas notas da fonte (`mapa III (1)`, com numeração própria). Nas legislativas de 2022 o sítio do SGMAI dá, em vez dos nomes da lista do ADN em Castelo Branco, a desistência de todos os candidatos: fica como nota e a lista não tem nomes |
| Marcas junto a um nome | Um nome seguido de «(Independente)», do partido, de uma chamada de nota ou de outra marca fica em `nome` como a fonte o escreve; não é retirado nem corrigido |
| Candidatos não eleitos às autarquias, 2013 a 2025 | Só o primeiro de cada lista à câmara em 2017, 2021 e 2025 (sítio do SGMAI); o mapa da CNE só nomeia eleitos |
| Linhas do mapa da CNE que não se leem como estão impressas | Sete: assembleia municipal de Lagos e freguesia de Lagos (São Sebastião e Santa Maria) em 2013; assembleias municipais de Penalva do Castelo, Vouzela e Santa Cruz e câmaras de Sernancelhe e Porto Moniz em 2025. Têm votos em colunas que não correspondem às listas. **Os votos por lista definitivos dessas linhas não estão carregados**; ficam a afluência, os eleitos e o apuramento provisório. Cada caso está em `data/overrides/`, com o motivo, e no relatório de qualidade. O mapa em PDF do Diário da República pode vir a resolvê-los |
| Eleitos de Vila e Roussas (Melgaço), 2013 | O mapa III dá-lhes outro nome e o código de outra freguesia; ligados por uma correção em `data/overrides/` |
| São João do Peso (Vila de Rei), 2013 | O mapa II chama-lhe «São Pedro do Peso»; as duas tabelas são ligadas pelo código, com nota |
| Eleitos em contradição com os mandatos, 2013 e 2025 | 48 listas em 2013 (quase sempre a sigla escrita de outra forma no mapa III) e 129 em 2025 (o mapa III nomeia menos eleitos do que os mandatos do mapa II em várias freguesias); listadas, sem correção |
| Mandatos diferentes do método de Hondt sem nota | Uma linha em 2013 (assembleia municipal de Castelo Branco) e cinco em 2025 (freguesias de Seia, em que o mapa II dá zero mandatos a uma lista que tem eleitos no mapa III); listadas, sem correção |
| Mais votantes do que inscritos no mapa de 2013 | Covelas (030906): 420 inscritos e 422 votantes; publicado como está |
| Assembleia de freguesia do Corvo no mapa de 2025 | O mapa de 2025 tem uma linha para o Corvo, que não tem órgãos de freguesia; os mapas anteriores não a têm |
| Autárquicas de 2009: mapa oficial | A folha de cálculo da CNE (`resultados_al2009.xls`) só tem o mapa I: sem mandatos, sem eleitos e sem o anexo que diz que coligações e grupos são as colunas `[A]` a `[D]`. Não foi carregada; o definitivo de 2009 vem do mapa em PDF |
| Eleitos por ler no mapa de 2009 | Sete blocos: assembleias municipais de Arganil, Mourão e Moita e freguesias de Coja, Moura da Serra, Santa Isabel (Lisboa) e Santo Ildefonso (Porto). O mapa não diz de que lista é cada nome; os resultados estão carregados |
| Colunas trocadas no mapa de 2009 | Em 58 linhas o mapa imprime os votos de uma lista na coluna de outra e o seu anexo ou os seus eleitos desmentem-no; uma correção em `data/overrides/` diz de que lista são. Em mais 12 só o provisório tem as colunas ao contrário: ficam como o mapa as imprime |
| Mandatos e eleitos no mapa de 2009 | Em 6 órgãos os mandatos do quadro II não são os dos eleitos da relação (Vinhais, Linda-a-Velha, Algés, Alfena, Deão e Tabuaço), quase sempre pela sigla; listados, sem correção |
| Freguesias com o nome trocado nos mapas de 2005 e 2009 | Em 2005 o mapa imprime quatro freguesias de Évora (Bacelo, Malagueira, Sé e São Pedro, Senhora da Saúde) sob o nome umas das outras; em 2009 troca os resultados das duas freguesias de Carreiras (Vila Verde). O escrutínio provisório e os inscritos dos outros atos desmentem-no: uma correção em `data/overrides/` diz de que freguesia é cada quadro, sem mudar os números, e as linhas trazem uma nota |
| Votos que não somam aos votantes no mapa de 2005 | 187 linhas; o próprio mapa assinala 156. Publicadas como estão, com a nota do mapa |
| Grupos de cidadãos no mapa de 2005 | O mapa numera-os em romano e enche a sigla com a letra X, e em 33 listas sem eleitos não se sabe qual é o número: ficam as leituras possíveis («I ou IX»). A denominação só existe no mapa onde a lista elegeu alguém (1 386 listas, com as coligações) |
| Eleitos das freguesias de Fafe em 2005 | O mapa só nomeia um eleito em cada uma das 36 freguesias; os mandatos por lista estão completos |
| Bretanha (Ponta Delgada) em 2005 | O mapa tem um quadro e um bloco sob um nome que não identifica uma freguesia da lista do ato: não estão carregados |
| Definitivo das legislativas abaixo do círculo | O quadro da CNE não desce ao concelho nem à freguesia; aí só existe o provisório |
| Quadros das legislativas que não fecham | Votos que não somam aos votantes em 26 linhas (1979, 1983, 1985, 1995, 1999, 2002, 2005, 2011); totais diferentes da soma dos círculos (inscritos em 1976 e 1979; votos de uma ou mais listas em 1976, 1979, 1983, 1985 e 1995); em 1983 o círculo de Fora da Europa tem três mandatos nas listas e dois no total. Publicados como estão |
| Inscritos dos concelhos nas legislativas de 1985, 1991 e 1995 | Em 14 concelhos das folhas do SGMAI (2, 2 e 10) os inscritos das freguesias somam mais do que os do concelho; votantes, brancos e nulos coincidem. Listados no aviso `soma-filhos` do relatório de cada ato e publicados como estão |
| Brancos e nulos das legislativas de 1976 | O quadro da CNE dá-os juntos; as linhas definitivas ficam sem brancos e sem nulos, e o valor conjunto fica em nota da fonte |
| Total de mandatos no quadro das legislativas | Só os quadros de 1979 a 1995 o imprimem por círculo; nos outros fica vazio e há só os mandatos por lista |
| Constituinte de 1975: definitivo | A CNE não publica quadro em folha de cálculo e o mapa oficial é uma digitalização com reconhecimento de texto fraco, que não foi lida; fica só o apuramento provisório |
| Reprodução por terceiros | Os ficheiros em bruto não são publicados (ADR 0005); o manifesto regista a origem |
| Sítio: histórico por freguesia | **Resolvida** ([ADR 0019](adr/0019-correspondencia-entre-territorios.md)): o histórico segue cada território pelas listas do INE, com as agregações de 2013 e as freguesias repostas em 2025 ligadas, sem somar territórios diferentes. Ficam sem histórico entre listas sete freguesias que a comparação do INE não alinha com a lista seguinte (170308 e 310801 em 1981; 100117, 110718, 110720, 110721 e 110725 em 1991) e os territórios que só uma fonte define |
| Comparação de uma união com as freguesias que a formaram | O sítio liga a união às freguesias anteriores, mas não soma os resultados destas: seria um valor que nenhuma fonte publica |
| Listas de candidatos na versão publicada | Resolvida na versão 0.3.0: as candidaturas com nome e a ligação entre atos vão em `eleicoes-pt-0.3.0-candidaturas.zip`, ao lado do arquivo de resultados ([ADR 0020](adr/0020-publicacao-das-listas-de-candidatos.md)). A 0.3.1 junta-lhes os candidatos da emigração de 2002 e 2005. As versões 0.1.0 e 0.2.0 têm só resultados |

## Contagens de controlo

Critérios de aceitação das cargas (a confirmar contra cada fonte):

| Período | Concelhos | Freguesias |
|---|---|---|
| 1976 | 304 | 4 035 — **carregado** (linha nacional do SGMAI) |
| 1979–1997 | 305 | 4 042 (1979), 4 050 (1982), 4 138 (1985), 4 208 (1989), 4 221 (1993), 4 241 (1997) — **carregado** |
| 2001–2012 | 308 | 4 252 (2001), 4 260 (2005 e 2009) — **carregado** |
| 2013–2024 | 308 | 3 092 (oito de Barcelos com letras no código) — **confirmado** em 2017 e 2021: lista do INE e folhas do SGMAI têm exatamente os mesmos códigos |
| desde as autárquicas de 2025 | 308 | 3 259 (dezoito com letras no código) — **confirmado**: lista do INE de 2025 e folhas do SGMAI |

Constituinte e legislativas até 1999 (linhas das folhas do SGMAI para territórios que existiam à
data do ato) — **carregado**: 304 concelhos em 1975 e 1976, 305 de 1979 a 1995, 308 em 1999;
freguesias 4 029 (1975), 4 031 (1976), 4 042 (1979 e 1980), 4 050 (1983), 4 095 (1985), 4 161 (1987),
4 208 (1991), 4 221 (1995), 4 241 (1999). Na folha de 1976 a linha nacional diz 4 036 freguesias e
há 4 031 linhas.

Presidenciais (linhas das folhas para territórios que existiam à data do ato) — **carregado**: 305
concelhos de 1976 a 1996 (em 1976, 304 e Macau), 308 desde 2001; freguesias 4 032 (1976), 4 042
(1980), 4 140 e 4 138 (voltas de 1986), 4 208 (1991), 4 221 (1996), 4 241 (2001), 4 260 (2006 e 2011),
3 092 (2016 e 2021), 3 259 (2026). Legislativas e europeias de 2002 a 2025 — **carregado**: 308
concelhos; 4 252 freguesias (2002, 2004, 2005), 4 260 (2009 e 2011), 3 092 (2014 a 2025). Madeira:
11 concelhos e 54 freguesias; Açores: 19 e 156.

Mandatos nas folhas carregadas: legislativas 226 no território nacional mais 4 no estrangeiro
(230, desde 2009 na própria folha); europeias 22 (2009), 21 (2014 a 2024); Madeira 47; Açores 57
(52 nas ilhas e 5 no círculo de compensação).

Círculos das legislativas: 24 em 1976; 22 desde 1979. Mandatos: 250 em 1975, 263 em 1976, 250 de
1979 a 1987, 230 desde 1991 (os valores depois de 1976 estão por confirmar contra os mapas).
