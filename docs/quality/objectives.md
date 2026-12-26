# Objetivos do projeto: estado e evidência

Estado em **2026-12-25**, no fim das Fases 0 a 6 do [roteiro](../roadmap.md). Uma linha por objetivo
do pedido inicial e do plano aprovado: **cumprido**, **parcial** ou **lacuna**, com a evidência que
qualquer pessoa pode repetir. Este ficheiro é escrito à mão; os relatórios por ato desta pasta são
gerados.

## Dados

| Objetivo | Estado | Evidência |
|---|---|---|
| Todos os atos eleitorais desde 25 de abril de 1974 | **cumprido, com dez atos parciais**: 86 de 86 atos gerais | Carregados: Constituinte (1), legislativas (18), presidenciais (13 voltas), autárquicas (14), europeias (9), Madeira (15, de 1976 a 2025), Açores (13, de 1976 a 2024), referendos (3). As regionais de 1976 a 1992 das duas regiões vêm de um livro da CNE que só dá as listas que elegeram ([ADR 0014](../adr/0014-regionais-dos-mapas-e-do-livro-da-cne.md)). As eleições autárquicas intercalares não fazem parte do conjunto. Ver [coverage.md](../coverage.md) |
| Resultados por território ao maior detalhe | **cumprido onde a fonte dá** | 64 atos descem à freguesia; as vinte regionais lidas dos mapas e do livro da CNE param no círculo (ilha nos Açores, concelho na Madeira) e os dois referendos de 1998 só têm o total nacional (o mapa oficial não desce mais e não há ficheiros do SGMAI). 355 437 resultados por território e órgão |
| Três órgãos autárquicos (CM, AM, AF) | **cumprido** | As catorze autárquicas têm os três órgãos nas folhas do SGMAI |
| Emigração e círculos fora do território | **cumprido onde a fonte dá** | Legislativas: círculos de fora no quadro da CNE (1976 a 2025); por país e consulado desde 1995 (ficheiros próprios do SGMAI de 1995 a 2005, folhas desde 2009), com a votação repetida na Europa em 2022 ([ADR 0018](../adr/0018-emigracao-1995-2005-e-votacao-repetida.md)). Sem fonte lida: emigração por país antes de 1995, estrangeiro nas presidenciais até 2006 e nas europeias até 2004 |
| Listas e votos por lista | **cumprido** | 2 453 362 linhas em `resultado_opcao`; a soma de votos, brancos e nulos é verificada contra os votantes em cada relatório |
| Candidatos | **parcial** | Listas completas dos sítios do SGMAI em 12 atos (legislativas de 2015 a 2025, europeias de 2019 e 2024, Madeira de 2019 a 2025, Açores de 2024): 32 542 candidaturas. Nas autárquicas de 2017, 2021 e 2025 os sítios só dão o primeiro nome de cada lista à câmara (4 559). Nas legislativas de 2002 e 2005, as listas dos dois círculos da emigração, das folhas «Candidatos» do ficheiro próprio (144 candidaturas). Para os restantes atos anteriores a 2015 não foi encontrada nenhuma lista oficial em formato legível |
| Eleitos | **parcial** | 144 687 nomes de eleitos: 142 833 dos mapas oficiais da CNE das autárquicas de 2013 a 2025 (três órgãos), 924 presidentes de câmara e 930 deputados dos sítios do SGMAI (legislativas de 2022 a 2025, europeias de 2019 e 2024, Madeira de 2023 a 2025, Açores de 2024). Os sítios de 2015 e 2019 não dizem quem foi eleito, e os mapas antigos em PDF ou digitalizados não foram lidos, nem os eleitos das vinte regionais vindas dos mapas e do livro da CNE |
| Presidente de junta e de câmara como campo derivado | **lacuna** | Não é calculado. Nas autárquicas de 2013 a 2025 os eleitos vêm do mapa oficial, com a posição na lista |
| Apuramento provisório e definitivo lado a lado | **cumprido** | 45 atos têm fonte definitiva (4 autárquicas, 18 legislativas, 3 referendos, 20 regionais; estas sem provisório); `resultado_fonte` guarda todas as leituras e cada relatório compara as duas |
| Proveniência em cada linha | **cumprido** | 0 linhas sem `fonte_id` ou `fonte_local` em 370 813 de `resultado_fonte` e 2 507 276 de `resultado_opcao_fonte` |
| Fontes oficiais primeiro; não oficiais assinaladas | **cumprido** | 169 fontes de atos, todas oficiais (SGMAI 112, CNE 55, INE 2). Nenhuma fonte comunitária está em uso |
| Nunca inventar dados | **cumprido** | Nenhum valor é estimado nem recalculado; o que falta está em «Lacunas conhecidas» de [coverage.md](../coverage.md) |
| Correções manuais versionadas | **cumprido** | `data/overrides/al-2013-09-29.yaml` e `al-2025-10-12.yaml`, cada correção com fonte e motivo; uma correção que deixe de ser precisa falha a construção |
| Pessoa ligada entre atos | **cumprido** | `just link`: 127 228 pessoas, 82 208 ligações pelo mesmo território e lista, 93 122 candidaturas sem ligação; nunca só pelo nome (ADR 0011). Publicada no sítio e no arquivo de candidaturas desde a versão 0.3.0 ([ADR 0020](../adr/0020-publicacao-das-listas-de-candidatos.md)) |
| Validação de cada ato | **cumprido** | 86 atos aprovados, 0 erros, 1 330 avisos explicados ([índice](README.md)); `just test-data`: 135 testes sobre os ficheiros completos |

## Sítio

| Objetivo | Estado | Evidência |
|---|---|---|
| Sítio de consulta | **cumprido, publicado com as listas de candidatos** | <https://nunoz.github.io/eleicoes-pt/>, publicado em 2026-12-25 e de novo em 2026-12-26 com `just site`: 86 atos, 2 004 documentos de resultados, 5 529 históricos, 127 228 pessoas, 186 páginas, cerca de 207 MB, dos quais 53 MB são os ficheiros de nomes ([ADR 0013](../adr/0013-sitio-estatico-em-python.md), [ADR 0020](../adr/0020-publicacao-das-listas-de-candidatos.md)). Os nomes das listas só existem em `dados/pessoas/`; as duas páginas que os mostram têm `noindex, nofollow` |
| Consulta com filtros | **cumprido** | Filtros em cascata por eleição, ato, órgão e território, guardados no endereço; indicadores; vistas de resultados, territórios (um nível inteiro de uma vez, por exemplo os 308 concelhos) e evolução; tabelas ordenáveis; descarga em CSV com a fonte em cada linha ([ADR 0015](../adr/0015-consulta-com-filtros-no-navegador.md)). Verificado no navegador em local: fundo claro e escuro, 375 px, teclado |
| Pesquisa por território, partido e candidato | **cumprido** | Com filtros por nível e distrito (territórios), por eleição e mandatos (partidos), por eleição e eleitos (candidatos). Verificado no navegador em local e nos testes de `tests/test_sitio.py`; o nome pesquisado não vai para o endereço |
| Listas e eleitos por território | **cumprido nos atos com nomes** | Vista «Listas e eleitos» da consulta, numa página sem indexação: nomes por lista, lugar, posição, eleito e fonte, nos 18 atos com candidaturas (180 078 linhas); onde duas fontes dão o mesmo lugar há uma linha por fonte ([ADR 0016](../adr/0016-listas-e-eleitos-por-territorio.md)). Verificado no navegador em local e nos testes |
| Histórico e comparação entre atos | **cumprido** | Gráfico de linhas e tabela da evolução para país, regiões, distritos, ilhas, concelhos e freguesias (5 529 documentos), com as siglas tal como cada fonte as escreve. Cada território é seguido pelas listas do INE com a tabela `territorio_correspondencia` (21 985 linhas, [relatório](correspondencia.md), [ADR 0019](../adr/0019-correspondencia-entre-territorios.md)); as uniões de 2013 e as freguesias repostas em 2025 ficam ligadas, nunca somadas |
| Mapas | **cumprido onde o ato tem os territórios da CAOP** | Separador «Mapa» da consulta: lista mais votada, percentagem de uma lista ou abstenção, por distrito, concelho ou freguesia, com os limites das edições de 2024 e 2025 da CAOP (DGT, CC BY 4.0). 84 dos 86 atos têm mapa em algum nível; as freguesias desenham-se inteiras de 2013 em diante e os concelhos desde 1999 ([mapas.md](mapas.md), [ADR 0017](../adr/0017-mapas-com-a-caop.md)). Sem limites anteriores a 2024: é lacuna |
| Fontes discriminadas junto de cada resultado | **cumprido** | Cada tabela de resultados tem a sua fonte e cada página de ato o quadro «que fonte dá o quê»; verificado por teste |
| Descargas | **cumprido** | [Versão 0.3.1](https://github.com/nunoz/eleicoes-pt/releases/tag/v0.3.1): resultados dos 86 atos em Parquet e CSV, a tabela `territorio_correspondencia`, manifesto e somas de verificação; as candidaturas com nome vão num arquivo à parte da mesma versão. A [0.3.0](https://github.com/nunoz/eleicoes-pt/releases/tag/v0.3.0) não tinha os candidatos da emigração de 2002 e 2005; a [versão 0.2.0](https://github.com/nunoz/eleicoes-pt/releases/tag/v0.2.0) não tinha a emigração de 1995 a 2005 nem a correspondência; a [0.1.0](https://github.com/nunoz/eleicoes-pt/releases/tag/v0.1.0) tinha os primeiros 66 atos |
| Acessibilidade e desempenho | **cumprido** (medição local) | Testes: HTML bem formado, `lang="pt-PT"`, ligações internas válidas, sem marcação perigosa. Revisão manual no navegador: um só `h1`, títulos sem saltos, campos com rótulo, sem transbordo a 375 px. Na consulta: separadores e gráfico utilizáveis por teclado, foco mantido no filtro usado, paleta dos gráficos verificada para os dois fundos, valores do gráfico repetidos em tabela. A lógica do script tem testes próprios (`tests/js/`). Medição de 2026-12-25 sobre o sítio construído, servido localmente com compressão, em Chrome 160: **axe-core 4.14.1** (regras WCAG 2.0, 2.1 e 2.2, A e AA, e boas práticas) em 21 páginas e estados (início, consulta em todos os separadores, mapa com leitura e com teclado, página de ato, fontes, cobertura, pesquisas, listas, privacidade, sobre), em claro, em escuro e a 375 px: 63 execuções, 0 violações, 0 transbordos; o contraste que o axe não decide sozinho (texto dos gráficos e leitura do mapa) foi medido à parte: mínimo 6,47:1 em claro e 8,3:1 em escuro. **Lighthouse 13.9.1** em 8 páginas, perfis de telemóvel e de computador: desempenho 99 a 100, acessibilidade 100, boas práticas 100, SEO 100 (63 em `pessoas.html`, que é `noindex` de propósito). A medição corrigiu: ícone do sítio em falta, título da consulta fora de ordem, cabeçalho vazio na coluna das barras, tabelas largas sem foco por teclado e salto do rodapé ao carregar a consulta. Não corre na integração contínua |
| Publicação do sítio | **cumprido** | Publicado por ordem do responsável em 2026-12-25, primeiro sem listas e depois com elas. `just publish` recusa correr sem `PUBLICAR=sim`, sem a lista de supressão ou sem o sítio construído |

## Repositório público

| Objetivo | Estado | Evidência |
|---|---|---|
| Sem segredos, caminhos pessoais ou dados em bruto | **cumprido** | `just check`: `gitleaks` sobre todo o histórico e a pasta de trabalho, `scripts/repo_guard.py` sobre todos os ficheiros versionados |
| Ficheiros em bruto fora do Git, com manifesto | **cumprido** | `data/manifest.yaml` com endereço, data, tamanho e `sha256` de cada ficheiro; 585 MB em local, dentro do teto de 5 GB |
| Licenças | **cumprido** | [ADR 0003](../adr/0003-licencas.md); `scripts/check_licences.py` verifica as dependências em cada `just check` |
| Dados pessoais e `privacy.md` | **parcial** | [privacy.md](../privacy.md) tem a base legal, o responsável (o dono do repositório), o contacto e o processo de retificação. As listas foram publicadas por decisão do responsável ([ADR 0020](../adr/0020-publicacao-das-listas-de-candidatos.md)) sem a avaliação de impacto, sem o teste de ponderação e sem a Deliberação n.º 660/2011 da CNPD, que o ADR 0006 pedia |
| Código em inglês britânico, documentação em português | **cumprido** | A pesquisa por grafias americanas em `src/`, `scripts/` e `tests/` só encontra os nomes das licenças; os documentos e o sítio estão em português europeu |
| Boas práticas de desenvolvimento | **cumprido** | `ruff`, `basedpyright` sem erros, 701 testes rápidos com 96 % de cobertura, analisadores como funções puras com amostras |
| Segurança no tratamento das fontes | **cumprido** | Lista fechada de servidores, `robots.txt` e ritmo por servidor, somas de verificação, limites de tamanho, arquivos lidos em memória. A recolha de páginas, os leitores de PDF e o sítio passaram por uma revisão de segurança antes de integrados |
| Decisões registadas | **cumprido** | Vinte registos em [docs/adr](../adr/README.md) |
| Uso mínimo de GitHub Actions | **cumprido** | Um só trabalho, só em pedidos de integração e nunca para documentação: 9 execuções em todo o projeto, de menos de um minuto cada. O GitHub corre ainda por si a atualização do grafo de dependências quando uma integração muda as dependências (4 execuções); pode ser desligada nas definições do repositório |
| Projeto de origem intocado | **cumprido** | O `git status` desse projeto, lido sem o alterar, não mostra alterações, e este repositório não refere o seu caminho |
| Versão de dados publicada | **cumprido** | [Versão 0.3.1](https://github.com/nunoz/eleicoes-pt/releases/tag/v0.3.1): `eleicoes-pt-0.3.1-resultados.zip` (60 MB), `eleicoes-pt-0.3.1-candidaturas.zip` (8 MB, 180 078 candidaturas de 18 atos e a ligação entre atos) e `SHA256SUMS` (ADR 0005, ADR 0020) |

## O que fica para o responsável

1. Manter `data/overrides/supressao.yaml`, fora do repositório. Está vazio: nenhum pedido de remoção
   tinha chegado até 2026-12-25. Um pedido aceite obriga a reconstruir os atos abrangidos, a
   republicar o sítio e a substituir o arquivo de candidaturas das versões que contenham o nome.
2. Ler os pedidos que cheguem pelo relato privado do GitHub ou pelos registos do repositório e
   responder no prazo de um mês ([privacy.md](../privacy.md)).
3. Se quiser fechar o que o ADR 0006 pedia: escrever a avaliação de impacto e o teste de ponderação,
   obter a Deliberação n.º 660/2011 da CNPD, e indicar um endereço de correio para quem não tem
   conta no GitHub.
4. Os ficheiros de nomes do sítio não levam `noindex` e, numa página de projeto do GitHub, o
   `robots.txt` não vale: só um domínio próprio os tira aos motores de busca (ADR 0013, ADR 0020).
