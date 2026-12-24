# ADR 0002 — Modelo de dados

Estado: aceite (2026-12-24)

## Contexto

O modelo tem de servir todos os atos desde 1975: eleições com listas, eleições presidenciais com
candidatos, referendos com respostas, apuramento de mandatos por círculo e resultados por território
até à freguesia ou ao posto consular. A investigação da Fase 0 mostrou que:

- o código territorial (DICOFRE) não é só numérico (há freguesias com letras desde 2013) nem estável:
  os Açores foram recodificados em 1976 e em 1994, Vizela, Trofa e Odivelas nascem em 1998, e as
  freguesias mudam em 2013 e em 2025;
- o ano não identifica um ato: há dois referendos em 1998, duas eleições regionais em 2024 e segundas
  voltas presidenciais;
- para o mesmo resultado existem com frequência duas fontes oficiais: o apuramento provisório do
  SGMAI e o mapa oficial da CNE publicado no Diário da República;
- os mandatos apuram-se por círculo, que não coincide com o território (emigração, compensação nos
  Açores, círculo único).

## Decisão

Tabelas em Parquet, nomes em português sem acentos, chaves substitutas inteiras ou textuais estáveis.

**Referência**

| Tabela | Chave | Conteúdo |
|---|---|---|
| `fonte` | `fonte_id` | entidade, título, URL, tipo (`oficial` / `comunitaria`), apuramento (`definitivo` / `provisorio`), licença ou base legal, datas de consulta e de atualização |
| `ato` | `ato_id` (ex.: `ar-2025-05-18`) | tipo, data, volta, âmbito (nacional, Açores, Madeira), designação, se é intercalar ou repetição |
| `orgao` | `orgao` | `AC`, `AR`, `PR`, `PE`, `ALRAA`, `ALRAM`, `CM`, `AM`, `AF`, `REF` |
| `territorio` | `territorio_id` | código tal como emitido (texto, `^\d{4}[0-9A-Z]{2}$` para o INE), sistema de códigos (`INE`, `SGMAI_ESTRANGEIRO`, `APP`), nível, nome, pai, `valido_de`, `valido_ate`, fonte |
| `territorio_correspondencia` | (`de_id`, `para_id`, data) | relação antigo → novo: `igual`, `agregado_em`, `desagregado_de`, `renomeado`, `recodificado`, `transferido`; parcial ou total; diploma legal |
| `territorio_alias` | (fonte, ato, chave da fonte) | correspondência entre a chave usada por cada fonte e `territorio_id`, com método e verificação |
| `circulo` | `circulo_id` | código (`AR:LISBOA`, `AC75:MACAU`), órgão, tipo (territorial, emigração, compensação, único), vigência |
| `circulo_territorio` | (`circulo_id`, `territorio_id`) | composição territorial do círculo por período |
| `partido` | `partido_id` | sigla canónica, nome, vigência |

**Opções de voto**

| Tabela | Chave | Conteúdo |
|---|---|---|
| `opcao` | `opcao_id` | uma opção de voto num ato e órgão: tipo (`lista`, `candidato`, `resposta`), sigla e denominação **como publicadas**, sigla normalizada, tipo de lista (partido, coligação, grupo de cidadãos), âmbito (círculo ou território onde concorre) |
| `opcao_componente` | (`opcao_id`, `partido_id`) | partidos que compõem uma coligação nesse ato e território |

**Resultados**

| Tabela | Chave | Conteúdo |
|---|---|---|
| `resultado_fonte` | (`ato_id`, `orgao`, `territorio_id`, `fonte_id`) | inscritos, votantes, brancos, nulos, mandatos a atribuir, tal como cada fonte publica |
| `resultado_opcao_fonte` | (… , `opcao_id`, `fonte_id`) | votos, percentagem publicada, mandatos |
| `resultado`, `resultado_opcao` | sem `fonte_id` na chave | a linha escolhida por precedência de fontes, com `fonte_id`, `granularidade` e `qualidade` |
| `mandato_circulo` | (`ato_id`, `orgao`, `circulo_id`, `opcao_id`) | mandatos atribuídos por círculo |

**Pessoas**

| Tabela | Chave | Conteúdo |
|---|---|---|
| `candidatura` | `candidatura_id` | ato, órgão, opção, círculo ou território, nome **como publicado**, posição na lista, efetivo ou suplente, eleito, fonte |
| `pessoa` | `pessoa_id` | nome normalizado |
| `pessoa_ligacao` | (`candidatura_id`) | `pessoa_id`, método, confiança, se foi revista à mão (regras no ADR 0006) |

**Regras transversais**

- Todas as linhas de facto têm `fonte_id` e `fonte_local` (ficheiro e página, folha ou linha).
- Precedência na escolha da linha canónica: oficial definitivo, depois oficial provisório, depois
  comunitária. As diferenças entre fontes ficam num relatório; nunca se fundem valores de fontes
  diferentes na mesma linha.
- Territórios sem código INE recebem códigos do sistema `APP` (`PT`, `PT-30`, `X-DE`,
  `X-DE-BERLIM`), nunca na coluna de código INE. Uma unidade não resolvida fica como
  `NAO_RESOLVIDO:<fonte>:<chave>` e falha a validação; **nunca se inventa um código**.
- A chave original de cada fonte é sempre preservada em `territorio_alias`.
- Campos derivados pelo projeto (presidente de junta, ligações entre pessoas, mandatos recalculados
  por Hondt) são marcados como derivados e nunca apresentados como dado da fonte.
- Chaves duplicadas fazem falhar a construção; nada é deduplicado em silêncio.

## Consequências

- O modelo é mais largo do que o do projeto de origem (quatro tabelas, chave `(acto, ano)`), mas
  cobre referendos, segundas voltas, círculos e várias fontes sem casos especiais.
- A tabela `territorio` tem de ser semeada a partir das listas e correspondências oficiais do INE
  antes de qualquer carga de resultados.
- Comparar anos ao nível da freguesia exige passar pela tabela de correspondência; seis freguesias
  de 2013 dividem-se por mais de uma nova, pelo que a relação é de muitos para muitos.

## Alternativas consideradas

- **Chave territorial = DICOFRE:** simples, mas o mesmo código designa lugares diferentes em épocas
  diferentes e há unidades sem código.
- **Uma só tabela de resultados com a fonte «melhor»:** perderia a comparação entre apuramento
  provisório e mapa oficial, que é a principal validação cruzada disponível.
- **Forçar referendos e presidenciais ao conceito de lista:** obrigaria a siglas fictícias.
