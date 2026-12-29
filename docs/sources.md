# Fontes

Inventário das fontes consultadas em **2026-12-24**. As regras de uso estão no
[ADR 0004](adr/0004-fontes-e-proveniencia.md); os termos de reutilização no
[ADR 0003](adr/0003-licencas.md). A cobertura por ato está em [coverage.md](coverage.md).

Legenda: **V** = conteúdo aberto e verificado nessa data; **L** = ligação confirmada (lista oficial
ou resposta HTTP 200), conteúdo por abrir; **N** = não verificado.

## Fontes oficiais

### SGMAI — folhas de cálculo por ato

Índice: <https://www.sg.mai.gov.pt/pt/AdministracaoEleitoral/Resultadoseleitorais/Pages/default.aspx>

Base `SG` = `https://www.sg.mai.gov.pt/pt/AdministracaoEleitoral/EleicoesReferendos`

| Atos | Padrão de URL | Formato | Estado |
|---|---|---|---|
| Constituinte 1975 | `SG/AssembleiaRepublica/Documents/AC1975.xls` | XLS, uma folha, linhas país/distrito/concelho/freguesia | V |
| Legislativas 1976–2005 | `SG/AssembleiaRepublica/Documents/AR{ano}.xls`; emigração em `AR{ano}_VOT_RESID_ESTRANG.xls` (1995–2005) | XLS | V 1991, 1999; L restantes |
| Legislativas 2009–2025 | `…/AR{2009,_2011,_2015}_Globais.xls`, `AR_2019_Globais.xlsx`, `AR{ano}/AR_{ano}_Globais.xlsx` | XLS/XLSX, folhas por nível, país e consulado | V 2011; L restantes |
| Presidenciais 1976–2026 | `SG/PresidenciaRepublica/Documents/PR_{ano}.xlsx` (1986: `_1`, `_2`); `PR_{ano}_Globais.xls(x)` desde 2011 | XLSX/XLS | V 1976, 2001, 2026 (1.ª volta); L restantes |
| Europeias 1987–1999 | `SG/ParlamentoEuropeu/Documents/PE{87,89,94,99}.zip` | ZIP com texto de largura fixa | V e carregados |
| Europeias 2004–2024 | `…/PE2004_RPais.xls`, `PE{2009,2014}_Globais.xls`, `PE2019_Globais.xlsx`, `PE-2024/PE2024_Globais.xlsx` | XLS/XLSX | V 2004, 2019; L restantes |
| Autárquicas 1976–2009 | `SG/AutarquiasLocais/Documents/AL-1976 a 2009/resultados_eleicoes_{CM,AM,AF}_{ano}.xlsx` | XLSX, folhas distrito, concelho, freguesia | V CM 1976; AM 1976 em parte; L restantes |
| Autárquicas 2013–2025 | `…/Resultados_eleicoes_{órgão}_2013.xlsx`, `resultados_eleicoes_{órgão}_2017.xlsx`, `Autarquicas-2021/…`, `Resultadoseleitorais/Documents/AL2025/resultados_eleicoes_AUT25_{órgão}.xlsx` | XLSX | V AF 2017; L restantes |
| Regionais Madeira 2007–2025 | `SG/Regionais/Documents/…ALRAM{ano}…` | XLS/XLSX | V 2007; L restantes |
| Regionais Açores 2024 | `SG/Regionais/Documents/ALRAA2024/Resultados_ALRAA2024.xlsx` | XLSX, com círculo de compensação | V |

Notas: os ficheiros abertos dizem «Escrutínio provisório». Os 42 ficheiros das autárquicas respondem
(HTTP 200). O servidor ignora pedidos parciais e há ficheiros grandes (AF 2017: 33 MB), pelo que a
leitura tem de ser em fluxo. Não foram encontrados no SGMAI: regionais dos Açores antes de 2024, da
Madeira antes de 2007, nem folhas de cálculo dos referendos (o de 2007 lê-se do sítio de resultados,
abaixo).

O que a leitura das 42 folhas das autárquicas (1976–2025) mostrou:

- **Três formatos.** De 1976 a 2021, três folhas por ficheiro (distrito ou região, concelho,
  freguesia) com as mesmas colunas, localizadas pelo rótulo. Em 2009 o total nacional repete-se no
  fim das outras folhas e o rodapé traz só o endereço do sítio. Em 2025 há uma folha única com uma
  coluna «tipo» e códigos de dois, quatro ou seis caracteres; uma linha do ficheiro da assembleia
  municipal não tem tipo.
- **Códigos dos totais sem significado fixo**: o total nacional é `230000`, `000000`, `500000` ou
  `8100` conforme o ano; `210000` é Ponta Delgada em 1976 e os Açores de 1979 a 1997. Os totais
  reconhecem-se pelo nome.
- **Ilhas com os códigos dos distritos de 1970** (19–22) até 2005; códigos do INE desde 2009.
- **Numeração própria de algumas freguesias novas**, diferente da do INE: ligadas pelo nome.
- **Coerência interna muito alta**: em 7 dos 14 atos não há uma única linha em que brancos + nulos +
  votos nas listas difira dos votantes nem um total diferente da soma das partes.
- Nenhum destes ficheiros tem nomes de pessoas.

O que a leitura das folhas da Constituinte e das legislativas de 1975 a 1999 mostrou:

- **Uma folha por ficheiro, igual nos dez atos**: uma linha por território, com o tipo (`P` país,
  `R` região, `D` distrito, `C` concelho, `F` freguesia) e as listas em grupos de quatro colunas.
- **Sem data nem tipo de apuramento.** O único sinal do ato dentro do ficheiro é o nome da folha
  («AR79»), que é verificado. O apuramento fica marcado como provisório (ADR 0004).
- **A mesma lista de 4 500 territórios em todos os anos**, com um código de mensagem por linha,
  explicado no rodapé: território que não existia, eleição não realizada, freguesia que acumula
  resultados de outras. Em 1999 a célula vem vazia em 54 linhas e como número noutras.
- **Ilhas com os códigos dos distritos de 1970** e duas linhas de região (`190000` Açores,
  `220000` Madeira).
- **Mandatos só nas linhas de país, região e distrito**; abaixo disso as colunas trazem zeros.
- **Emigração fora da folha.** De 1995 a 2005 há um segundo ficheiro, com outro formato em cada
  ano (um quadro simples em 1995; folhas por continente, por mesa e, em 2002 e 2005, listas de
  candidatos depois). Lido por continente, país e consulado, e as listas de candidatos dos dois
  círculos em 2002 e 2005; as folhas por mesa e de cadernos não são lidas
  ([ADR 0018](adr/0018-emigracao-1995-2005-e-votacao-repetida.md)).
- Coerência interna: em nenhuma das cerca de 45 000 linhas a soma de brancos, nulos e votos nas
  listas difere dos votantes.

**Folhas com uma coluna por candidato ou lista** (presidenciais de 1976 a 2026, legislativas desde
2002, europeias desde 2004, regionais) — o que a leitura mostrou:

- uma folha por nível (distritos e regiões, concelhos, freguesias e, nalguns anos, continentes,
  países e consulados). Os rótulos das colunas mudam de ano para ano (`inscritos`/`inscr`,
  `brancos`/`em_branco`, `mandatos`/`mand`, e `votos` em vez de `votantes` em 2022); as colunas são
  lidas pelo rótulo e um rótulo desconhecido faz falhar a leitura;
- os totais são reconhecidos pelo nome («Resultados Globais», «Território Nacional», «Total no
  País», «Estrangeiro»), porque os códigos mudam (o país é `230000`, `500000`, `50` ou `81`). O
  mesmo total fecha várias folhas: fica uma cópia, depois de se verificar que todas coincidem;
- até 2001 as presidenciais têm uma coluna `indicador` com um código explicado no rodapé («500 =
  Não existia na data da eleição»): esses territórios não são carregados; as outras mensagens
  ficam na linha;
- os códigos vêm como texto ou como número (sem o zero inicial), com dois, quatro ou seis
  caracteres; na folha dos concelhos de 2015 falta-lhes o último zero;
- a data do ato vem no título, ou o ano na coluna `ano`; o título com a data do despacho
  normativo não é lido como data do ato;
- as notas de rodapé («a) Votação não realizada…») ficam em `fonte_nota` e na linha que as
  invoca; o endereço e o contacto do serviço, no rodapé das folhas de 2002 a 2005, não são
  guardados;
- o livro das legislativas de 2005 repete tudo numa folha no formato de 1975–1999; não é lida
  (fica anotada);
- as europeias de 1987 a 1999 são ZIP com texto de largura fixa (`sgmai_texto`), em dois formatos:
  - **1987, 1989, 1994:** três membros `Pe<aa>d.txt`, `Pe<aa>c.txt` e `Pe<aa>f.txt` (distritos,
    regiões e país; concelhos; freguesias), em CP850. Registo: código (6), nome (30), mensagem
    (3), n.º de concelhos (3) e de freguesias (4), um campo sempre a zero (3), inscritos,
    votantes, brancos e nulos (7 cada) e um grupo por lista — sigla (9), votos (7), mandatos (3).
    Sem data: o ano está no nome dos membros. Os códigos das ilhas são os dos distritos de 1970
    (19 a 22), como nas folhas das legislativas da época;
  - **1999:** um membro `ELPE` com registos de 820 caracteres, descritos em `pe99fich.doc`, no
    próprio arquivo: tipo de linha (P, R, D, C, F), tipo de eleição, data (`ddmmaa`), mandatos e
    mandatos por atribuir, percentagens e vinte grupos de lista. A data e o tipo de eleição são
    conferidos em cada registo; as percentagens não são lidas;
  - o significado das mensagens (100, 500, 600 e as dos concelhos criados em 1998) só consta de
    `pe99msg.doc`, no arquivo de 1999, e é usado nas palavras dessa nota também para os anteriores;
  - os mandatos só se leem no registo nacional: nos restantes, os campos estão a zero.

### SGMAI — microsítios de resultados

Índice: <https://www.eleicoes.mai.gov.pt/> (39 ligações; as 32 raízes testadas responderam).

| Geração | Atos | Como serve os dados |
|---|---|---|
| HTML estático | 1999–2002 | árvore de diretórios por distrito, concelho, freguesia |
| HTML pré-gerado | 2004–2007 (inclui referendo de 2007) | páginas por território; **referendo de 2007 carregado** |
| JSON estático `static-data/` | 2009–2019 | `territory-results`, `territory-children`, `candidates` |
| JSON estático `assets/static/`, chaves `LOCAL-DDCCFF` | 2021–2024 | resultados; estrangeiro em `FOREIGN-…` |
| JSON estático com identificadores inteiros | autárquicas 2025, presidenciais 2026 | identificadores opacos, sem código INE |

#### Listas de candidatos em JSON (carregadas, [ADR 0011](adr/0011-candidaturas-e-pessoas.md))

Consultadas em 2026-12-24 sob `https://www.eleicoes.mai.gov.pt/<sítio>/`. O servidor não tem
`robots.txt` (404). Três formatos:

| Formato | Atos (sítio) | Pedido | Eleitos |
|---|---|---|---|
| `static-data/candidates/PARTIES-CANDIDATES-<eleição>-<chave>-PAGE-<n>-ELECTED-<TRUE\|FALSE>.json` | legislativas 2015 e 2019, europeias 2019, Madeira 2019, autárquicas 2017 | um por círculo (`LOCAL-DD0000`, `FOREIGN-800000`…) e página | só nas europeias de 2019; nos outros a resposta «eleitos» é igual à das listas, e não é carregada |
| `assets/static/candidates/parties-candidates-<eleição>-<chave>-<n>-<true\|false>.json` e `assets/static/configurations.json` | legislativas 2022, 2024 e 2025, europeias 2024, Madeira 2023, 2024 e 2025, Açores 2024, autárquicas 2021 | idem; a configuração dá a data do ato | resposta própria, com mandatos por lista |
| `assets/static/candidate/candidates-electionId=1-…-page=<n>.json` | autárquicas 2025 | duas páginas para o país; distritos, concelhos e listas por nome, sem códigos | o presidente de cada câmara (`state`) |

O que os ficheiros dizem e não dizem:

- Legislativas, europeias e regionais: listas completas, com efetivos e suplentes, por círculo. Nos
  Açores, as ilhas e o círculo de compensação.
- Autárquicas: **só o primeiro nome de cada lista à câmara municipal**, pedido por distrito ou
  região; a lista que tem o presidente vem marcada. Nada para assembleias municipais e de freguesia.
- Sem nomes de eleitos: legislativas de 2015 e 2019 e Madeira de 2019.
- A configuração do sítio das europeias de 2024 dá a data de 2024-06-07 (o ato é de 2024-06-09);
  a diferença fica em nota.
- No sítio da Madeira de 2023 a resposta das listas dá zero mandatos a todas e a dos eleitos nomeia
  os 47: os mandatos conferem-se pela segunda.
- Listas sem nomes no sítio: uma no círculo de Fora da Europa nas legislativas de 2022 e outra nas
  de 2025; nove, dezasseis e cinco listas à câmara em 2017, 2021 e 2025.
- **Sem ficheiros de candidatos (404):** europeias de 2009 e 2014, legislativas de 2009 e 2011,
  Madeira de 2011 e 2015, autárquicas de 2009 e 2013, e os órgãos AM e AF em todos os atos.

Os JSON de resultados não trazem nomes de eleitos.

### SGMAI — outros documentos

Referendo de 2007 (`/referendoIVG2007/`): uma página por território, `R<código>.html` (resultados) e
`C<código>.html` (comparação com junho de 1998, que contém os mesmos valores de 2007). São lidas as
4 589 páginas `C` (país, 2 regiões, 18 distritos, 308 concelhos, 4 260 freguesias), a um pedido por
segundo, seguindo os menus de cada página a partir de `C0.html`; ficam guardadas num só arquivo com
uma entrada no manifesto ([ADR 0012](adr/0012-paginas-pdf-e-referendos.md)). As páginas trazem o ano
do ato, não a data, e um contador de freguesias por apurar, que é zero em todas. As páginas servidas
incluem um script de telemetria da rede de distribuição, que não é dado e não é lido.

- Listas de candidatos admitidos em PDF: legislativas 2022, 2024, 2025 (por círculo), 2002; 1999 em
  `.doc` (inclui deputados eleitos); presidenciais 2016, 2021, 2026; europeias 2004, 2019, 2024. (L)
- Registo dos Eleitos Locais: listas de presidentes de câmara e de junta de 2013, 2017, 2021 e 2025.
  <https://www.sg.mai.gov.pt/pt/AdministracaoEleitoral/Autarquias/RegistoEleitosLocais/Pages/default.aspx> (L)

### CNE — mapas oficiais e folhas de cálculo

Índice: <https://www.cne.pt/content/eleicoes-referendos-resultados-oficiais>.
Base `CNE` = `https://www.cne.pt/sites/default/files/dl`. O `robots.txt` pede 10 segundos entre pedidos.

| Conteúdo | Atos | Formato | Estado |
|---|---|---|---|
| Mapa oficial (cópia do Diário da República) | todos os atos desde 1975, exceto autárquicas 1976–1985 | PDF; os antigos são digitalizações (1975 com OCR fraco, 1985 e 1987 só imagem, autárquicas 1989–1997 só imagem) | V em amostras |
| Mapa oficial em folha de cálculo, autárquicas | 2009 (`resultados_al2009.xls`), 2013, 2017, 2021, 2025 (ZIP com ODS/XLSX) | resultados, percentagens e mandatos, **eleitos dos três órgãos**, anexo de coligações e grupos de cidadãos | 2013, 2017, 2021 e 2025 carregados; 2009 só tem o mapa I, sem anexo (V): não carregado, lê-se o PDF |
| Quadro de resultados por círculo | legislativas 1976–2025 (18 atos) | ZIP com ODS e XLSX ou XLS | **carregados** os 18 |
| Presidentes de câmara | autárquicas 1976–2005 (`ce_al{ano}.pdf`) | PDF com texto | V: nove ficheiros, um presidente por concelho; carregados ([ADR 0027](adr/0027-presidentes-de-camara-publicados-pela-cne.md)) |
| Mapa oficial das autárquicas num só PDF | 2001 (`resultados_al_2001.pdf`, 722 páginas), 2005 (`resultados_al_2005.pdf`, 732 páginas, 3,9 MB), 2009 (`resultados_al_2009.pdf`, 1 064 páginas) | PDF com texto, cifrado sem palavra-passe; por distrito, quadros de resultados e relação dos eleitos dos três órgãos | **carregados** os resultados e os eleitos de 2005 ([ADR 0022](adr/0022-eleitos-de-um-mapa-que-so-da-nomes.md)) e os de 2009, estes com a retificação (`resultados_al_2009_rectificacao_dr.pdf`, 4 páginas, [ADR 0028](adr/0028-retificacoes-e-blocos-recuperados-de-2009.md)) e menos 7 blocos de eleitos ([ADR 0023](adr/0023-eleitos-de-um-mapa-impresso-em-colunas.md), [ADR 0026](adr/0026-resultados-definitivos-dos-mapas-em-pdf.md)); 2001 lido em 2026-12-26 e por carregar |
| Mapa oficial dos referendos | 1998-06-28 (`resultados_rn_2_98.pdf`), 1998-11-08 (`resultados_rn_4_98.pdf`), 2007 (`resultados_rn_1_2007.pdf`) | PDF com texto, cifrado sem palavra-passe; uma linha nacional. O de novembro de 1998 tem também a pergunta regional por região proposta. O PDF por distrito de 2007 é só imagem | **carregados** os três (total nacional) |
| Regionais 1976–1996 consolidado | `res_alr.pdf` | livro de 75 páginas, texto e gráficos: totais por círculo (só das listas que elegeram) e eleitos | **carregados** os dez atos de 1976 a 1992; 1996 serve de controlo; eleitos por região dos mesmos dez atos |
| Mapa oficial das regionais | Açores 1976–2020, Madeira 1976–2004 (`cne/alr/`, um PDF por ato ou por data) | PDF com texto, impresso de lado, de 1996 em diante; digitalização só em imagem de 1976 a 1992 | **carregados** os dez atos de 1996 a 2020, com os eleitos por círculo; os de imagem ficam listados, por ler |
| Mapa oficial das legislativas | 1999 (`resultados_ar_1999.pdf`), 2002, 2005, 2009, 2011, 2015 (`ar2015_mapa_oficial_resultados.pdf`), 2019 (`2019ar_mapa_oficial_resultados.pdf`); retificações de 2009 e 2011 | PDF com texto: deputados por círculo e lista, e o mesmo quadro de resultados que a folha | **carregados** os deputados ([ADR 0029](adr/0029-mapas-nacionais-da-cne.md)). De 1976 a 1995 (`resultados_ar_{ano}.pdf`) é só imagem: os deputados foram **transcritos** ([ADR 0032](adr/0032-deputados-transcritos-dos-mapas.md)), com as retificações `resultados_ar_1976_rectificacao.pdf` e `resultados_ar_1995_rectificacao2.pdf`; `resultados_ar_1995_rectificacao1.pdf` só corrige o quadro e não é usada; de 2022 em diante os deputados vêm do SGMAI |
| Mapa oficial das europeias | 1999 (`resultados_pe_1999.pdf`), 2004, 2009, 2014, 2019, 2024; retificação de 2014 | PDF com texto: uma linha nacional por lista e os deputados | **carregados** ([ADR 0029](adr/0029-mapas-nacionais-da-cne.md)). 1987, 1989 e 1994 têm um OCR que troca letras e algarismos |
| Resultados das europeias por distrito, região e estrangeiro | 1999, 2004, 2009, 2014, 2019, 2024 (`{ano}_pe_resultados_distrito.pdf`) | PDF com texto, uma página, com os dados da ata do apuramento geral | **carregados** ([ADR 0029](adr/0029-mapas-nacionais-da-cne.md)); todas as linhas e colunas somam |
| Relação de deputados europeus | 1987, 1989, 1994, 1999, 2004 (`ce_pe{ano}.pdf`) | PDF com texto, uma página | **carregados** até 1999 ([ADR 0029](adr/0029-mapas-nacionais-da-cne.md)); a de 2004 repete os nomes do mapa |
| Mapa oficial das presidenciais | 1996 (`resultados_pr_1996.pdf`), 2001, 2006, 2011 (o mapa que a retificação n.º 7/2011 publicou de novo), 2016, 2021 e as duas voltas de 2026 | PDF com texto: uma linha nacional por candidato e o candidato eleito; sem votos por país | **carregados** ([ADR 0029](adr/0029-mapas-nacionais-da-cne.md)). 1976, 1980, 1986 (duas voltas) e 1991 são só imagem: o total e o eleito foram **transcritos** ([ADR 0031](adr/0031-totais-transcritos-das-presidenciais.md)) |
| Listas de candidaturas (sorteio) | autárquicas 2013, 2017, 2025 | folha de cálculo ao nível da lista, sem nomes de pessoas | V 2017, 2025 |
| Listas de candidatos | legislativas 2025, regionais 2024 e 2025 | PDF por círculo | N |

A CNE declara que os mapas das autárquicas de 1976, 1979, 1982 e 1985 não foram publicados no Diário
da República.

O que a leitura dos mapas de 2017 e 2021 mostrou (cada arquivo tem quatro tabelas: resultados,
percentagens e mandatos, eleitos, anexo de coligações e grupos de cidadãos):

- **Os códigos impressos não são fiáveis.** No mapa de resultados de 2017 as linhas de Aljustrel e a
  câmara de Almodôvar têm códigos de distrito; no de 2021 o mapa de eleitos e o anexo dão códigos
  numéricos às oito uniões de Barcelos que têm letras. Os nomes são coerentes entre tabelas, por isso
  as tabelas juntam-se pelo nome e o código é depois verificado contra a lista do INE (ADR 0007).
- **As tabelas contradizem-se em casos pontuais**: siglas escritas de outra forma («B.E.» e «BE»,
  «ipc» e «IPC»), uma coligação com mais um partido no mapa de eleitos, mandatos em falta para uma
  lista. Publica-se o que cada tabela diz e os casos ficam nos relatórios de qualidade.
- **Notas de rodapé** como «(1)» nos nomes remetem para uma legenda no fim do mapa de resultados,
  que é guardada (`fonte_nota`). «(P)» marca plenário de cidadãos eleitores.
- Os nomes das uniões de freguesias vêm por extenso; o SGMAI abrevia-os e omite «União das
  freguesias de».

O que os mapas de 2013 e 2025 trouxeram de diferente:

- **2013**: cada livro tem duas folhas vazias além da tabela e uma coluna antes do código, vazia
  exceto por um número nas linhas que uma retificação alterou (não é guardada). O anexo junta sigla
  e denominação numa célula («[SIGLA - DENOMINAÇÃO]»). No mapa III cada lista é uma célula com a
  sigla e os eleitos em linhas separadas. A legenda numera as notas «1)» e as linhas referem-nas
  como «(1)». Um cabeçalho de bloco do mapa III não tem código.
- **2025**: os rótulos das colunas da afluência passam a estar por extenso e os códigos vêm como
  texto, exceto nas linhas retificadas. Cinco dessas linhas têm os votos em colunas que não são as
  das suas listas.
- **Linhas que não se leem como estão impressas** (duas em 2013, cinco em 2025) e um bloco de
  eleitos com o nome e o código de outra freguesia (2013) estão em `data/overrides/`, com o motivo;
  os votos por lista dessas linhas não são carregados (adenda ao ADR 0007).
- **Um território com dois nomes** (São João do Peso em 2013, «São Pedro do Peso» no mapa II): as
  tabelas ligam-se pelo código quando órgão, concelho e código coincidem e não há outra linha por
  ligar.

O que a leitura dos quadros das legislativas mostrou ([ADR 0010](adr/0010-definitivo-por-circulo.md)):

- **Dois formatos**: até 2015, uma linha por círculo e três colunas por lista; desde 2019, uma
  coluna por círculo e três linhas por lista. Os endereços não seguem um padrão único (2015, 2019 e
  2022 estão na raiz de `dl/`).
- **A data do ato** vem no título até 2011; em 2019 o título só tem o ano; em 2015, 2022, 2024 e
  2025 só há a data em que a CNE assinou o quadro. O leitor confere a que existir.
- **Colunas sobrantes** dentro de algumas listas (1987, 1991, 1999, 2005), vazias; uma coluna com
  valores onde não devia haver faz falhar a leitura.
- **1976**: os Açores e a Madeira são quatro círculos (Angra do Heroísmo, Horta, Ponta Delgada,
  Funchal) e os brancos e nulos vêm juntos.
- **Os quadros não fecham sempre**: votos que não somam aos votantes (1979, 1983, 1985, 1995, 1999,
  2002, 2005, 2011), totais diferentes da soma dos círculos (1976, 1979, 1983, 1985, 1995) e um
  mandato a mais no círculo de Fora da Europa em 1983. Tudo listado nos relatórios de qualidade.
- **Folha da CNE das autárquicas de 2009** (`resultados_al2009.xls`): tem só o mapa I — sem
  mandatos, sem eleitos e sem o anexo que diz que coligações e grupos são `[A]` a `[D]`. Não foi
  carregada: os votos dessas colunas não teriam lista.

### Diário da República

Publicação legal dos mapas oficiais. Padrão dos ficheiros recentes:
`https://files.diariodarepublica.pt/1s/AAAA/MM/NNNSS/PPPPPPPPPP.pdf`. As páginas do portal são geradas
por JavaScript; o projeto usa as cópias alojadas pela CNE e regista a referência do Diário da
República de cada mapa.

### INE — códigos e correspondências territoriais

Classificação «Código da divisão administrativa», em `https://smi.ine.pt/Versao/Download/<id>`:

| Id | Conteúdo | Formato |
|---|---|---|
| 10678 | Lista completa, revisão de 2025 (3 259 freguesias, 308 municípios) | XLSX |
| 10586 | Códigos lado a lado em 1960, 1970, 1981, 1991, 2001, 2011, 2021 | XLSX |
| 9160 | Correspondência de 2013 (4 260 → 3 092 freguesias) | XLSX |
| 10677, 10698 | Correspondências de 2025 (135 uniões extintas, 302 freguesias repostas) | XLSX |
| 8994 | Revisão de 1994, com a recodificação dos Açores | PDF |
| 315, 308, 89, 53, 323 | Alterações entre recenseamentos, 1970–2021 | PDF |

O ficheiro 10636 tem erros de código e não é usado.

A coluna de 2021 do ficheiro 10586 é a lista de referência do território para as autárquicas de 2017
e 2021 (29 distritos e ilhas, 308 municípios, 3 092 freguesias, com os nomes oficiais).

As sete datas do ficheiro 10586 estão alinhadas por território: cada linha dá o código e o nome que
o mesmo território teve em cada data. É essa correspondência que traduz os códigos antigos das ilhas
e, com as correspondências de 2013 (9160) e de 2025 (10677 e 10698), é dela que sai a tabela
`territorio_correspondencia` ([ADR 0019](adr/0019-correspondencia-entre-territorios.md),
[relatório](quality/correspondencia.md)). O ficheiro 10678 (revisão de 2025) é a referência das
autárquicas de 2025.

### Tribunal Constitucional e CNE — partidos e coligações

Consultadas em 2026-12-28 para o registo de partidos ([ADR 0033](adr/0033-siglas-normalizadas.md)); cada
entrada de `src/eleicoes_pt/partidos.yaml` diz de que página vem.

- **V** <https://www.tribunalconstitucional.pt/tc/partidos.html>: partidos registados, com nome, sigla e
  data. Não lista os extintos.
- **V** Páginas de partidos e quadros da CNE (`https://www.cne.pt/partido/…`, quadros III e IV): partidos
  extintos, mudanças de sigla e composição das coligações AD, APU, FEPU e FRS.
- **V** Acórdãos n.º 145/87 (CDU) e n.º 286/92 (AD-A).

### DGT — Carta Administrativa Oficial de Portugal (CAOP)

<https://www.dgterritorio.gov.pt/atividades/cartografia/cartografia-tematica/caop>. Versões de 1.0
(2001) a 2025, CC BY 4.0. Não foi encontrado produto vetorial oficial anterior a 2001.

**Carregadas** (2026-12-25) as edições de 2024 e de 2025, para os mapas do sítio
([ADR 0017](adr/0017-mapas-com-a-caop.md)); grupo `geografia` do catálogo, 284 MB:

| Edição | Servidor | Arquivos | Tamanho |
|---|---|---|---|
| 2024 | `www.dgterritorio.gov.pt/sites/default/files/ficheiros-cartografia/` | `CAOP_Continente_2024-gpkg.zip`, `CAOP_RAA_2024-gpkg.zip`, `CAOP_RAM_2024-gpkg.zip` | 108,9 + 15,3 + 14,9 MB |
| 2025 | `geo2.dgterritorio.gov.pt/caop/` | `CAOP_Continente_2025-gpkg.zip`, `CAOP_RAA_2025-gpkg.zip`, `CAOP_RAM_2025-gpkg.zip` | 111,6 + 15,9 + 15,2 MB |

- **Termos e `robots.txt`** (consultados em 2026-12-25): CC BY 4.0, com atribuição à DGT e
  indicação de alterações. `www.dgterritorio.gov.pt` não exclui a pasta dos ficheiros;
  `geo2.dgterritorio.gov.pt` não tem `robots.txt`; `ogcapi.dgterritorio.gov.pt` exclui tudo e não
  é usado.
- **Formato**: cada arquivo tem um GeoPackage por parte do país (os Açores têm dois: grupo
  ocidental, e grupos central e oriental). Camadas lidas: `<parte>_distritos` (`dt`, `distrito`),
  `<parte>_municipios` (`dtmn`, `municipio`) e `<parte>_freguesias` (`dtmnfr`, `freguesia`), com os
  códigos do INE. Sistemas de coordenadas: EPSG:3763 (continente), 5014 (grupo ocidental), 5015
  (central e oriental) e 5016 (Madeira).
- **Contagens**: 18 distritos e 11 ilhas, 308 municípios nas duas edições; 3 092 freguesias em
  2024 e 3 259 em 2025.
- **Três nomes** diferem dos da tabela do INE (ilha da Graciosa, Calheta de São Jorge, Praia da
  Vitória): estão em `data/overrides/limites.yaml`.
- **Atribuição** no sítio: «Limites administrativos: CAOP (edição), Direção-Geral do Território,
  CC BY 4.0; geometria simplificada por este projeto».

## Fontes só para validação cruzada

| Fonte | Motivo |
|---|---|
| Conjuntos da CNE no dados.gov.pt (33, arquivados em 2023-06-07, CC BY 4.0) | Param em 2013; esquemas inconsistentes; «Autárquicas 2005» é cópia de 1982; o `robots.txt` exclui `/api/` e `/s/` |
| `eleicoes.cne.pt` | Inacessível na data da consulta; só HTML; cobre atos até 2012 |
| Assembleia da República, dados abertos, [«Informação de Base»](https://www.parlamento.pt/Cidadania/Paginas/DAInformacaoBase.aspx), legislaturas I a VII | Nomes dos deputados na grafia da Assembleia, que não é a do mapa oficial; serviu só para confrontar a transcrição de 1976 a 1995 ([ADR 0032](adr/0032-deputados-transcritos-dos-mapas.md)), sem copiar valores |

## Fontes comunitárias (recurso, não oficiais)

| Repositório | Licença declarada | Proveniência declarada |
|---|---|---|
| `centraldedados/eleicoes-legislativas` | PDDL no README; sem ficheiro de licença | CSV de tretas.org; aponta CNE e MAI como origem |
| `RuiNelson/EleicoesPortuguesas` | MIT | recolhido do sítio do MAI; declara não ser fonte autoritativa |

Com as folhas de cálculo do SGMAI a cobrir todas as legislativas até à freguesia, nenhuma das duas
é necessária para resultados. Ficam registadas para o caso de uma lacuna concreta o justificar.

## Termos de reutilização

Não foram encontrados termos de reutilização do SGMAI nem da CNE (ver ADR 0003). Recomenda-se um
pedido escrito às duas entidades.
