# ADR 0004 — Fontes e proveniência

Estado: aceite (2026-12-24)

## Contexto

O inventário da Fase 0 (`docs/sources.md`) mostrou que existem fontes oficiais para quase todos os
atos, com papéis diferentes:

- o **SGMAI** publica uma folha de cálculo por ato desde 1975, em regra até à freguesia, mas os
  ficheiros abertos dizem «Escrutínio provisório»;
- a **CNE** publica o mapa oficial de cada ato (cópia do Diário da República), que é o resultado
  definitivo e traz os nomes dos eleitos; os mapas recentes existem em folha de cálculo, os antigos
  são digitalizações;
- os microsítios do SGMAI servem JSON estático com resultados e, em alguns atos, nomes de candidatos;
- os conjuntos da CNE no dados.gov.pt foram arquivados em 2023, param em 2013 e têm erros (o ficheiro
  «Autárquicas 2005» é uma cópia de 1982); o `robots.txt` do portal exclui `/api/` e `/s/`;
- os repositórios comunitários usados pelo projeto de origem não são fontes oficiais.

O responsável decidiu: fontes oficiais primeiro; comunitárias só onde não houver oficial, assinaladas
e com referência; os ficheiros em bruto não são publicados; o site mostra as fontes de forma
discriminada.

## Decisão

**Hierarquia de fontes**

| Nível | Fonte | Uso |
|---|---|---|
| 1 | Mapa oficial da CNE / Diário da República | resultado definitivo; eleitos |
| 2 | Folhas de cálculo e JSON do SGMAI | resultado ao grão mais fino; candidatos; marcado como provisório |
| 3 | Outras publicações oficiais (CNE `ce_al*.pdf`, registo de eleitos locais do SGMAI, jornais oficiais regionais) | eleitos e casos em falta |
| 4 | Fontes comunitárias com licença declarada | só onde os níveis 1 a 3 não existam; `oficial = falso` |

- A linha canónica de cada resultado vem do nível mais alto disponível **para esse grão**. Os níveis
  1 e 2 coexistem: o definitivo ao grão em que o mapa o publica, o provisório abaixo dele. As
  diferenças entre os dois ficam num relatório por ato.
- Os conjuntos da CNE no dados.gov.pt e o sítio `eleicoes.cne.pt` servem apenas para validação
  cruzada; o pipeline não os descarrega de forma automática.
- Media e agregadores privados não são fonte de dados.

**Proveniência**

- Cada ficheiro em bruto tem entrada em `data/manifest.yaml` (URL, data de consulta, tamanho,
  `sha256`, fonte). O URL fica registado com o ficheiro, ao contrário das caches do projeto de origem.
- Cada linha de facto tem `fonte_id` e `fonte_local` (ficheiro, folha ou página, linha).
- A tabela `fonte` é publicada e mostrada no site junto de cada tabela de resultados, com selo
  visível para apuramento provisório e para fonte não oficial.

**Recolha**

- Agente de utilizador honesto, com o nome do projeto e o URL do repositório; sem dados pessoais.
- `robots.txt` respeitado, incluindo `Crawl-delay` (10 s em `www.cne.pt`); limite de pedidos por
  domínio; lista de domínios permitidos; sem contornar desafios anti-robô.
- Um ficheiro já presente e com o `sha256` do manifesto não volta a ser pedido.
- Erros de rede fazem falhar a recolha desse ato; nunca se transformam em territórios em falta.

**Integridade**

- Nunca se inventam valores nem códigos. O que não existe em fonte oficial fica como lacuna em
  `docs/coverage.md`.
- Valores recalculados (por exemplo inscritos a partir de percentagens) são proibidos quando a fonte
  publica o valor.
- Cada carga verifica a data do ato dentro do ficheiro e as contagens esperadas de territórios.
- Uma fonte comunitária entra com o commit fixado e é substituída quando surgir a oficial.

## Consequências

- O dados.gov.pt deixa de ser fonte do pipeline; os ficheiros já obtidos servem para comparação.
- Para 1976–1985 nas eleições locais só existe apuramento provisório: a CNE declara que não houve
  publicação no Diário da República.
- O conjunto publicado distingue sempre «definitivo» de «provisório», o que obriga o site a
  explicá-lo.

## Alternativas consideradas

- **Só mapas oficiais:** rigor máximo, mas sem grão de freguesia na maioria dos atos e com OCR em
  massa para os anos antigos.
- **Só SGMAI:** simples e completo ao grão fino, mas publicaria como finais valores que a própria
  fonte declara provisórios.
