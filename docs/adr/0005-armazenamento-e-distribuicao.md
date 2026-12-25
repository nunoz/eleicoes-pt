# ADR 0005 — Armazenamento e distribuição

Estado: aceite (2026-12-24)

## Contexto

Os ficheiros em bruto ocupam centenas de megabytes em dezenas de milhares de ficheiros e vão crescer
com PDF e folhas de cálculo. Parte das fontes não tem termos de reutilização explícitos (ADR 0003) e
o responsável decidiu não redistribuir os ficheiros em bruto. Os dados processados são demasiado
grandes e voláteis para viver no histórico do Git.

## Decisão

- **Em bruto:** `data/raw/<fonte>/...`, só em local, ignorado pelo Git. Nunca é publicado.
- **Manifesto:** `data/manifest.yaml`, versionado, com uma entrada por ficheiro ou por lote: URL,
  data de consulta, tamanho, `sha256`, fonte e licença ou base legal. É a prova de origem e deteta
  fontes que mudaram ou desapareceram.
- **Correções manuais:** `data/overrides/*.yaml`, versionadas, cada uma com motivo e referência à
  fonte. Nunca se editam os dados processados.
- **Processados:** `data/processed/*.parquet`, ignorados pelo Git, gerados por `just build` e
  publicados como ficheiros de uma **GitHub Release** (Parquet e CSV comprimido), com versão
  semântica, registo de alterações e somas de verificação.
- **Amostras de teste:** `tests/fixtures/`, pequenas (menos de 1 MB no total por analisador),
  versionadas, sem nomes de pessoas além dos indispensáveis ao teste.
- **Site:** os dados que o site consulta são exportados por `just export` a partir dos processados e
  não são versionados.
- **Sem Git LFS** e sem submissões a serviços externos (Zenodo, Internet Archive) sem decisão
  expressa do responsável.

## Consequências

- Quem clona o repositório não consegue reconstruir o conjunto a partir de fontes que desapareçam;
  obtém os dados processados pela Release e a origem pelo manifesto. Fica dito em `docs/coverage.md`.
- A integração contínua não tem acesso aos ficheiros em bruto nem aos processados: testa os
  analisadores com amostras. A validação completa corre em local e o relatório fica em
  `docs/quality/`.
- Um pedido de apagamento de dados pessoais obriga a substituir os ficheiros da Release afetada
  (ADR 0006).

## Alternativas consideradas

- **Publicar o bruto em Releases:** tornaria o pipeline reproduzível por terceiros, mas redistribui
  material sem termos de reutilização claros. Rejeitado pelo responsável.
- **Git LFS:** a quota gratuita de largura de banda esgota-se depressa num repositório público.
- **Parquet no Git:** incha o histórico a cada reconstrução e impede o apagamento efetivo.

## Adenda (2026-12-25)

Como ficou a distribuição, depois de escrita (`eleicoes-pt export`, `just export <versão>`):

- **Dois arquivos por versão.** `eleicoes-pt-<versão>-resultados.zip` tem as tabelas sem listas de
  candidatos (atos, fontes, territórios, resultados e todas as leituras por fonte), em Parquet por ato
  e em CSV comprimido para as tabelas principais, o manifesto e um `LEIA-ME.md` com as fontes.
  `eleicoes-pt-<versão>-candidaturas.zip` tem as candidaturas com nome e a ligação entre atos; só é
  escrito a pedido (`--com-pessoas`) e com a lista de supressão presente, mesmo vazia.
- **A Release pública leva só o arquivo de resultados** enquanto as condições do ADR 0006 e de
  `docs/privacy.md` não estiverem cumpridas pelo responsável. Os nomes dos candidatos à Presidência
  da República fazem parte dos resultados (ADR 0009, ADR 0013).
- **Reprodutível:** os mesmos dados dão os mesmos bytes; `SHA256SUMS` acompanha os arquivos.
- **Site:** o ponto «Site» acima fica sem efeito. O sítio é escrito por `just site` a partir dos
  processados (ADR 0013); `just export` passa a ser o comando da versão de dados.
- **Publicação do sítio:** `just publish` envia `site/dist` para o ramo `gh-pages` e recusa correr
  sem a indicação expressa do responsável (`PUBLICAR=sim`), sem a lista de supressão ou sem o sítio
  construído.
