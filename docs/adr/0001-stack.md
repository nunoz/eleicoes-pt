# ADR 0001 — Stack técnica

Estado: aceite (2026-12-24)

## Contexto

Projeto de uma só pessoa, repositório público, com contribuidores ocasionais. O volume é pequeno (alguns
milhões de linhas), mas as fontes são heterogéneas: JSON estático, folhas de cálculo antigas, PDF com
texto e PDF digitalizado. O pipeline tem de ser determinístico e reproduzível em local; a integração
contínua deve gastar o mínimo possível.

## Decisão

- **Linguagem:** Python `>=3.12` (desenvolvimento em 3.13), pacote em `src/eleicoes_pt/`.
- **Ambiente e dependências:** `uv`, intervalos `~=` no `pyproject.toml`, `uv.lock` versionado e nunca
  editado à mão. Atualizações em lote, manuais.
- **Qualidade:** `ruff` (lint, formatação, regras `S` de segurança), `basedpyright` em modo `standard`,
  `pytest` com avisos tratados como erros, `hypothesis` no método de Hondt e nos normalizadores,
  `pre-commit`, `gitleaks`, e um `justfile` com `just check` como única porta de entrada.
- **Extração:** `httpx` (TLS verificado, timeouts, limite de pedidos por domínio, lista de domínios
  permitidos), `pdfplumber` para PDF com texto, `ocrmypdf` + Tesseract (`por`) para digitalizações, e um
  leitor de folhas de cálculo que cubra `.xls`, `.xlsx` e `.ods` (a fixar na Fase 2, depois de testado
  com as amostras reais).
- **Dados:** Parquet como formato canónico, DuckDB como motor de transformação e de validação. SQL
  versionado em ficheiros, executado por Python. Contratos de dados como esquemas `pyarrow` mais
  asserções SQL.
- **Site:** Astro estático em TypeScript, consulta no navegador sobre Parquet (DuckDB-WASM), MapLibre
  com GeoJSON derivado da CAOP, Pagefind para territórios e partidos. O detalhe fecha-se no arranque
  da Fase 4.
- **Integração contínua:** GitHub Actions com um workflow e um job, só em `pull_request`, sem matriz,
  sem agendamentos. Tudo corre primeiro em local com `just check`. A validação dos dados processados e
  a publicação do site correm em local.
- **Idioma:** código, comentários, mensagens de registo, testes e commits em inglês britânico
  (Conventional Commits). Documentação e site em português europeu. Os nomes de tabelas e colunas do
  conjunto de dados são termos do domínio e ficam em português sem acentos.

## Consequências

- Quem contribui precisa só de `uv` e `just`; `gitleaks` e Tesseract são necessários apenas para as
  verificações completas e para OCR.
- A integração contínua não consegue reexecutar a ingestão (os ficheiros em bruto não estão no
  repositório): valida os analisadores com amostras pequenas e versionadas.
- Sem `dbt`, a ordem das etapas e a linhagem ficam a cargo do próprio pipeline e da documentação.

## Alternativas consideradas

- **dbt-core + dbt-duckdb:** útil com muitas camadas e várias pessoas; aqui acrescenta configuração e
  uma dependência pesada para poucas dezenas de modelos.
- **pandera / pydantic para contratos:** bons para validar em memória; as asserções SQL sobre Parquet
  cobrem o mesmo com menos dependências. Reavaliar se os contratos crescerem.
- **Datasette:** exige servidor; o Datasette Lite (WASM) fica como hipótese para exploração livre.
- **mypy / pyright:** `basedpyright` já é usado pelo autor noutro projeto e é mais rápido.
- **Git LFS para dados processados:** quotas de largura de banda inadequadas a um repositório público
  (ver ADR 0005).
