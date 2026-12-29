# Roteiro

Plano de fases revisto depois da Fase 0. Cada fase tem um branch, um ou mais pedidos de integração e
um portão verificado por comando, com relatório em `docs/quality/`.

## O que a Fase 0 mudou

- As folhas de cálculo do SGMAI cobrem todos os atos nacionais e locais desde 1975, em regra até à
  freguesia. Passam a ser a base dos resultados; o JSON dos microsítios fica para candidatos e
  validação.
- Os mapas oficiais das autárquicas de 2009 a 2025 existem em folha de cálculo na CNE, com os eleitos
  dos três órgãos. O analisador de PDF do projeto de origem deixa de ser necessário para o piloto e
  fica como validação cruzada.
- O código territorial é texto, muda no tempo e tem de ser versionado antes de carregar resultados.
- Cada resultado pode ter duas fontes oficiais (provisória e definitiva); guardam-se as duas.

## Reaproveitamento do projeto de origem

| Componente | Destino |
|---|---|
| Convenções de código territorial, normalização de nomes, siglas canónicas, tipos de lista | adaptar (cerca de 220 linhas) |
| Analisador dos mapas oficiais de 2013 e 2017 em PDF e os seus testes | adaptar mais tarde, como validação cruzada |
| Leitores do JSON do SGMAI (chaves `LOCAL-` e identificadores inteiros) | adaptar: usar os inscritos publicados, aceitar códigos com letras, falhar em erros de rede, nunca inventar códigos |
| Leitor das folhas ODS da CNE (legislativas) | adaptar a todos os quadros 1976–2025, com círculos da emigração e somas de controlo |
| Carregadores dos conjuntos do dados.gov.pt e de repositórios comunitários | descartar como fonte; os ficheiros já obtidos servem para comparação |
| Carga incremental em DuckDB partilhado, ligações a outras áreas | descartar |
| Hooks, skills, agentes, verificação de licenças, modelos de issue | portar em versão reduzida |

Erros do projeto de origem que não se herdam: «autárquicas 2005» iguais a 1982, ilhas descartadas em
1982–2009, oito freguesias de Barcelos filtradas, inscritos recalculados a partir de percentagens,
códigos de freguesia inventados, Constituinte de 1975 tratada como legislativa.

## Estado

| Fase | Estado |
|---|---|
| 0 Descoberta | concluída |
| 1 Estrutura | concluída |
| 2 Piloto | concluída em 2026-12-24: autárquicas de 2017 e 2021 carregadas e validadas ([relatórios](quality/README.md)) |
| 3a Folhas do SGMAI | em curso. Lote 1 (2026-12-24): as catorze autárquicas de 1976 a 2025. Lote 2 (2026-12-24): Constituinte de 1975, legislativas de 1976 a 2025, presidenciais de 1976 a 2026, europeias de 2004 a 2024, regionais da Madeira de 2007 a 2025 e dos Açores de 2024 — 59 atos carregados ([relatórios](quality/README.md)). Ficam por ler, já descarregados: europeias de 1987 a 1999 (texto de largura fixa, passam para a Fase 3d), emigração das legislativas de 1995 a 2005 e repetição do círculo da Europa em 2022 |
| 3b Definitivo da CNE | em curso. Lote 1 (2026-12-24): mapas oficiais das autárquicas de 2013 e 2025, com eleitos, e correções versionadas em `data/overrides/`. Lote 2 (2026-12-24): quadros de resultados por círculo das dezoito legislativas de 1976 a 2025 ([ADR 0010](adr/0010-definitivo-por-circulo.md)). A folha das autárquicas de 2009 não tem mandatos nem o anexo das coligações e fica para o mapa em PDF (Fase 3d) |
| 3c Pessoas | concluída em 2026-12-24: listas de candidatos dos sítios do SGMAI em quinze atos (2015–2025), tabela `fonte_ficheiro`, ligação de pessoas entre atos e lista de supressão ([ADR 0011](adr/0011-candidaturas-e-pessoas.md)). Os eleitos dos mapas antigos em PDF (autárquicas de 2005, regionais de 1976 a 1996, presidentes de câmara de 1976 a 2005) passam para a Fase 3d, com as outras fontes que pedem extração de texto |
| 3d Digitalizações e referendos | concluída em 2026-12-25. Lote 1: europeias de 1987, 1989, 1994 e 1999, dos arquivos de texto de largura fixa do SGMAI. Lote 2: referendos de 1998 (mapa oficial da CNE, total nacional) e de 2007 (mapa oficial e sítio de resultados do MAI até à freguesia) — 66 atos carregados. Ficam como lacunas documentadas em `coverage.md`: emigração das legislativas de 1995 a 2005, e eleitos dos mapas em PDF ou digitalizados |
| 4 Site | concluída em 2026-12-25: sítio estático escrito pelo pacote (`just site`), com página por ato, consulta por território até à freguesia, histórico até ao concelho, pesquisa de territórios, partidos e candidatos, e a fonte junto de cada tabela ([ADR 0013](adr/0013-sitio-estatico-em-python.md)). Construído e verificado em local; publicado na fase 10 |
| 5 Publicação | concluída em 2026-12-25, salvo o que cabe ao responsável: `just export` escreve os arquivos de uma versão, a Release de dados leva só os resultados, `just publish` está pronto e recusa correr sem autorização ([ADR 0005](adr/0005-armazenamento-e-distribuicao.md), adenda). O estado de cada objetivo está em [quality/objectives.md](quality/objectives.md) |
| 6 Regionais em falta | concluída em 2026-12-25: as vinte eleições regionais sem folhas do SGMAI — Açores de 1996 a 2020 e Madeira de 1996 a 2004 dos mapas oficiais da CNE, e as duas regiões de 1976 a 1992 do livro da CNE, só com as listas que elegeram ([ADR 0014](adr/0014-regionais-dos-mapas-e-do-livro-da-cne.md)) — 86 atos carregados. Ficam como lacunas: os mapas digitalizados de 1976 a 1992, os eleitos destes atos e tudo o que está abaixo do círculo |
| 7 Consulta interativa | concluída em 2026-12-25: uma consulta única com filtros em cascata (eleição, ato, órgão, território), indicadores, vistas de resultados, territórios e evolução, tabelas ordenáveis, gráficos em SVG, descarga em CSV e filtros nas três pesquisas ([ADR 0015](adr/0015-consulta-com-filtros-no-navegador.md)). Sem dependências novas. Verificada no navegador em local. Os mapas ficam para um lote próprio, com a CAOP como fonte nova |
| 8 Listas e eleitos | concluída em 2026-12-25: vista dos nomes de cada lista e dos eleitos por ato, órgão e território, numa página sem indexação ligada à consulta ([ADR 0016](adr/0016-listas-e-eleitos-por-territorio.md)). Verificada no navegador em local |
| 9 Mapas | concluída em 2026-12-25: limites das edições de 2024 e 2025 da CAOP (DGT), simplificados pelo projeto, e separador «Mapa» na consulta, por lista mais votada, percentagem de uma lista ou abstenção ([ADR 0017](adr/0017-mapas-com-a-caop.md)). 84 dos 86 atos têm mapa em algum nível ([quality/mapas.md](quality/mapas.md)). Verificada no navegador em local |
| 10 Sítio publicado | 2026-12-25, por decisão do responsável: o sítio está em <https://nunoz.github.io/eleicoes-pt/>, publicado com `just publish` no ramo `gh-pages`, primeiro sem as listas de candidatos (`just site --sem-pessoas`) |
| 11 Emigração e votação repetida | concluída em 2026-12-25: voto dos residentes no estrangeiro nas legislativas de 1995, 1999, 2002 e 2005 por continente, país e consulado, dos ficheiros próprios do SGMAI, e votação repetida no círculo da Europa em 2022 ([ADR 0018](adr/0018-emigracao-1995-2005-e-votacao-repetida.md)); nenhum ficheiro de resultados catalogado fica por ler |
| 12 Correspondência entre territórios | concluída em 2026-12-25: tabela `territorio_correspondencia` das listas e correspondências do INE (1981 a 2025) e histórico por freguesia no sítio, por linhagem ([ADR 0019](adr/0019-correspondencia-entre-territorios.md)) |
| 13 Listas publicadas | 2026-12-25, por decisão do responsável ([ADR 0020](adr/0020-publicacao-das-listas-de-candidatos.md)): o sítio passa a ter as listas de candidatos e de eleitos e a ligação de pessoas, e a versão 0.3.0 o arquivo de candidaturas. Responsável e contacto em [privacy.md](privacy.md); a avaliação de impacto e a deliberação da CNPD que o ADR 0006 pedia não foram feitas |
| 14 Candidatos da emigração | concluída em 2026-12-26: listas dos círculos da Europa e de Fora da Europa nas legislativas de 2002 e 2005, das folhas «Candidatos» dos ficheiros da emigração ([ADR 0018](adr/0018-emigracao-1995-2005-e-votacao-repetida.md), adenda); versão 0.3.1 dos dados |
| 15 Presidentes derivados | concluída em 2026-12-26: presidente da câmara e presidente da junta como campo derivado e marcado, nas autárquicas de 2013 a 2025, do mapa oficial da CNE ([ADR 0021](adr/0021-presidentes-como-campo-derivado.md)); tabela `cargo_derivado`, três verificações novas e nota própria na vista de listas do sítio |
| 16 Eleitos do mapa de 2005 | concluída em 2026-12-26: 43 302 eleitos dos três órgãos nas autárquicas de 2005, do mapa oficial num só PDF, com os territórios ligados pelo nome e 39 correções versionadas ([ADR 0022](adr/0022-eleitos-de-um-mapa-que-so-da-nomes.md)). Os mapas de 2001 e de 2009 foram lidos e ficam por carregar, com o motivo; as relações de deputados das regionais de 1996 a 2020 e os presidentes de câmara de 1976 a 2005 ficam para lotes próprios; versão 0.4.0 dos dados |
| 17 Eleitos do mapa de 2009 | concluída em 2026-12-26: 42 210 eleitos dos três órgãos nas autárquicas de 2009, do mapa oficial impresso em colunas, lido pela posição de cada nome na página; 86 blocos em que o mapa não diz de que lista é cada nome ficam de fora, cada um confirmado por uma correção versionada ([ADR 0023](adr/0023-eleitos-de-um-mapa-impresso-em-colunas.md)). O número de eleitos por órgão confere com os mandatos do escrutínio provisório em 4 627 dos 4 646 órgãos carregados; versão 0.5.0 dos dados |
| 18 Redesenho do sítio | publicado em 2026-12-28, à ordem do responsável: menu de cinco entradas, página inicial com pesquisa, lista de atos por ano, páginas de ato mais curtas, documentos com índice, pesquisa global e escolha de tema ([ADR 0024](adr/0024-organizacao-pesquisa-e-tema-do-sitio.md)) |
| 19 Deputados regionais | concluída em 2026-12-28: 1 049 eleitos dos vinte atos regionais lidos dos mapas oficiais (por círculo, 1996 a 2020) e do livro da CNE (por região, 1976 a 1992) ([ADR 0025](adr/0025-deputados-regionais-dos-mapas-e-do-livro.md)); publicada na versão 0.6.0 |
| 20 Página de território | publicada em 2026-12-28: resumo da última eleição de cada órgão, evolução em gráfico e todos os atos, um órgão de cada vez; acessibilidade e desempenho medidos de novo, em três motores ([ADR 0024](adr/0024-organizacao-pesquisa-e-tema-do-sitio.md), ponto 9) |
| 21 Definitivo de 2009 | concluída em 2026-12-28: resultados dos três órgãos do mapa oficial das autárquicas de 2009, lidos pela posição na página, com as siglas dos grupos de cidadãos e 4 363 presidentes derivados ([ADR 0026](adr/0026-resultados-definitivos-dos-mapas-em-pdf.md)); publicada na versão 0.6.0 |
| 22 Definitivo de 2005 | concluída em 2026-12-28: resultados dos três órgãos do mapa oficial das autárquicas de 2005, lidos dos quadros lado a lado pela posição na página, com as notas do mapa, as denominações dos grupos de cidadãos e 4 443 presidentes derivados ([ADR 0026](adr/0026-resultados-definitivos-dos-mapas-em-pdf.md)); publicada na versão 0.6.0 |
| 23 Presidentes de câmara de 1976 a 2005 | concluída em 2026-12-28: 2 750 presidentes, um por concelho e ato, da relação da CNE, numa tabela própria (`cargo_publicado`) e na vista de listas do sítio, comparados com a lista mais votada e com os derivados de 2005 ([ADR 0027](adr/0027-presidentes-de-camara-publicados-pela-cne.md)); publicada na versão 0.6.0 |
| 24 Retificação de 2009 | concluída em 2026-12-28: câmaras e assembleias municipais de Oeiras e de Sintra, da declaração que retifica o mapa, e 78 blocos de eleitos recuperados com uma segunda leitura ([ADR 0028](adr/0028-retificacoes-e-blocos-recuperados-de-2009.md)); publicada na versão 0.6.0 |
| 25 Mapas nacionais | concluída em 2026-12-28: 1 775 deputados (legislativas de 1999 a 2019, europeias de 1987 a 2014), sete Presidentes eleitos, catorze totais nacionais definitivos e as europeias desde 1999 por distrito, região e estrangeiro, dos mapas oficiais da CNE com texto ([ADR 0029](adr/0029-mapas-nacionais-da-cne.md)); publicada na versão 0.6.0 |
| 26 Estudo das digitalizações | concluída em 2026-12-28: 173 páginas lidas por dois programas e comparadas com valores conhecidos; nada carregado ([ADR 0030](adr/0030-estudo-das-digitalizacoes.md)). A transcrição que propunha foi feita nas fases 28 e 29 |
| 27 Versão 0.6.0 | publicada em 2026-12-28: os lotes 19 e 21 a 25 numa só versão dos dados e do sítio, com os dois arquivos e as somas de verificação; acessibilidade e desempenho medidos de novo |
| 28 Totais das presidenciais de 1976 a 1991 | concluída em 2026-12-28: total definitivo de cinco voltas e quatro Presidentes eleitos, transcritos da imagem do mapa oficial para `data/transcricoes/` e conferidos pelas somas ([ADR 0031](adr/0031-totais-transcritos-das-presidenciais.md)); publicada na versão 0.7.0 |
| 29 Deputados de 1976 a 1995 | concluída em 2026-12-28: 1 969 dos 1 973 deputados eleitos em oito legislativas, transcritos da imagem dos mapas oficiais com três leituras, marcados nome a nome com a página; quatro ficaram em dúvida e por carregar, e uma amostra de 300 não mostrou erros ([ADR 0032](adr/0032-deputados-transcritos-dos-mapas.md)); publicada na versão 0.7.0 |
| 30 Versão 0.7.0 | publicada em 2026-12-28: os lotes 28 e 29, por ordem do responsável, com os dois arquivos, as somas de verificação e o sítio |
| 31 Siglas normalizadas | concluída em 2026-12-28: registo de partidos e coligações com fonte, tipo de lista lido dos mapas da CNE, tabelas `lista_identidade`, `partido` e `coligacao_partido`, e o sítio com séries, cores, filtros, pesquisa e página dos partidos por identidade ([ADR 0033](adr/0033-siglas-normalizadas.md), [relatório](quality/siglas.md)). Sítio publicado em 2026-12-28; dados publicados na versão 0.8.0 |
| 32 Versão 0.8.0 | publicada em 2026-12-29, por ordem do responsável: as tabelas de siglas e a coluna `tipo_lista` do lote 31, com os dois arquivos e as somas de verificação; os resultados e as candidaturas são os da 0.7.0 |
| 33 Nomes apresentados | concluída em 2026-12-29: coluna derivada `nome_apresentado`, o nome publicado com maiúsculas iniciais e partículas minúsculas, em `candidatura` e `cargo_publicado`, e o sítio com os nomes nessa forma ([ADR 0034](adr/0034-nomes-apresentados.md)); publicada na versão 0.9.0 |
| 34 Versão 0.9.0 | publicada em 2026-12-29, por ordem do responsável: o lote 33, com os dois arquivos, as somas de verificação e o sítio; os resultados são os da 0.8.0 |
| 35 Notas no lugar de nomes | concluída em 2026-12-29: a legenda do mapa III das autárquicas de 2017 e de 2021 e a desistência de uma lista nas legislativas de 2022 passam a notas da fonte; saem três linhas de `candidatura` que não eram pessoas ([lacunas](coverage.md)); publicada na versão 0.9.1 |
| 36 Versão 0.9.1 | publicada em 2026-12-29, por ordem do responsável: o lote 35, com os dois arquivos, as somas de verificação e o sítio; os votos e os mandatos são os da 0.9.0 |
| 37 Gráficos com dezasseis listas | concluída e publicada no sítio em 2026-12-29, por ordem do responsável: até dezasseis listas por gráfico, em oito cores e dois estilos, a abrir com as seis maiores e as que tiveram eleitos, e escolha por etiquetas e pesquisa ([ADR 0035](adr/0035-graficos-com-dezasseis-listas.md)). Acessibilidade e desempenho medidos de novo ([resultados](quality/objectives.md)); as duas correções que daí saíram foram publicadas no mesmo dia, com o lote 38 |
| 38 Evolução por ato | concluída e publicada no sítio em 2026-12-29, por ordem do responsável: a evolução abre em barras, uma por ato, com destaque de uma lista e das coligações em que entrou; as linhas passam à vista «Tendência», com oito listas no máximo ([ADR 0036](adr/0036-evolucao-por-ato.md)) |
| 39 Apresentação do sítio | concluída e publicada no sítio em 2026-12-29, por ordem do responsável: textos longos num painel lateral, notas das fontes cortadas a duas linhas, a página de um ato com o que tem e um órgão de cada vez, documentos com uma só coluna lateral e tabelas longas recolhidas, a cobertura a abrir com os atos carregados, e os filtros de território e do mapa com o nome de cada nível, só com os que têm resultados e com os concelhos dos Açores e da Madeira sob a sua região ([ADR 0037](adr/0037-paineis-separadores-e-tabelas-recolhidas.md)). Acessibilidade e desempenho medidos de novo ([resultados](quality/objectives.md)) |
| 40 Proporções do mapa | concluída e publicada no sítio em 2026-12-29, por ordem do responsável: o mapa tem o tamanho do que mostra e a forma do território, e os grupos de ilhas dos Açores estão mais próximos, à mesma escala ([ADR 0038](adr/0038-proporcoes-do-mapa.md)) |

Desvio na Fase 2: a tabela `territorio` foi semeada com a coluna de 2021 da comparação 1960–2021 do
INE, que é a lista em vigor nos dois atos do piloto. A revisão de 2025 e a correspondência de 2013
entram na Fase 3a, com os atos que precisam delas (`territorio_correspondencia` e vigências).

Desvio na Fase 3a: cada ato usa como referência a primeira lista do INE posterior à sua data, e a
revisão de 2025 para as autárquicas de 2025 (ADR 0008). A correspondência de 2013 não foi precisa
para carregar os atos; a tabela `territorio_correspondencia`, que liga o mesmo território entre
atos, passa para a Fase 4, onde é usada.

Desvio na Fase 4: o sítio não usa Astro, DuckDB-WASM, MapLibre nem Pagefind (ADR 0013). A consulta
com filtros, indicadores, tabelas ordenáveis, gráficos e descarga em CSV entrou depois, na Fase 7
([ADR 0015](adr/0015-consulta-com-filtros-no-navegador.md)), sem mudar essa escolha. O histórico
ao nível da freguesia, que ficou então como lacuna, entrou na fase 12 com a tabela
`territorio_correspondencia`. Os
mapas chegaram na fase 9, e a medição com Lighthouse e axe foi feita localmente em 2026-12-25
(resultados em [`quality/objectives.md`](quality/objectives.md)); não corre na integração contínua.

## Fases

| Fase | Entrega | Portão |
|---|---|---|
| 0 Descoberta | ADR 0001–0006, `sources.md`, `coverage.md`, este roteiro | documentos coerentes entre si |
| 1 Estrutura | pacote, `justfile`, `pre-commit`, hooks, skills e agentes, `CLAUDE.md`, ficheiros comunitários, integração contínua mínima, repositório público | `just check` verde; `gitleaks` limpo em todo o histórico; sem caminhos pessoais nem dados em bruto |
| 2 Piloto | tabela `territorio` (INE 2025 e correspondência de 2013); autárquicas 2021 e 2017: três órgãos em SG, mapa oficial da CNE, eleitos; manifesto; relatório de qualidade | 308 concelhos; 3 092 freguesias; votos por lista + brancos + nulos = votantes; mandatos = método de Hondt ou diferença explicada; chaves únicas; proveniência em todas as linhas; provisório contra definitivo reportado |
| 3a Folhas do SGMAI | restantes autárquicas 1976–2025, Constituinte, legislativas, presidenciais, europeias, Madeira 2007–2025, Açores 2024 | mesmas invariantes por ato; contagens de controlo de `coverage.md` |
| 3b Definitivo da CNE | folhas das autárquicas 2013 e 2025; quadros das legislativas 1976–2025, com mandatos por círculo em `resultado_opcao` | totais por círculo iguais aos do quadro; mandatos somam ao total do ato, ou a diferença fica listada |
| 3c Pessoas | candidatos do JSON do SGMAI; ligação entre atos pelas regras do ADR 0006 e do ADR 0011 | nenhum campo pessoal além dos permitidos; ligações com método e confiança; nenhuma ligação só por nome |
| 3d Digitalizações e referendos | referendos de 1998 e 2007; regionais 2000–2020; eleitos dos mapas em PDF com texto (autárquicas 2005, regionais 1976–1996, presidentes de câmara 1976–2005) e dos mapas antigos por OCR, onde a qualidade o permita | cada célula da matriz fica carregada ou documentada como lacuna |
| 4 Site | pesquisa por território, partido e candidato; histórico e comparação; mapas; fontes discriminadas; páginas de cobertura e qualidade; descargas | construção sem erros; WCAG AA sem violações automáticas; ligações internas válidas; fontes visíveis em cada tabela |
| 5 Publicação | documentação final, `privacy.md`, Release de dados, comando de publicação pronto | Release criada; **site por publicar**, à espera do responsável e das condições do ADR 0006 |

## Descargas previstas

Estimativa: folhas do SGMAI cerca de 600 MB, ficheiros da CNE cerca de 300 MB, CAOP cerca de 300 MB.
Total abaixo de 1,5 GB, dentro do teto autorizado de 5 GB.

## Verificação final

`docs/quality/objectives.md` lista cada objetivo do projeto com estado e evidência: cobertura por
ato, invariantes, fontes não oficiais em uso, limpeza do repositório, idioma do código, execuções da
integração contínua.
