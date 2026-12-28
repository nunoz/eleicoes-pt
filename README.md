# eleicoes-pt

Conjunto de dados aberto com os resultados de todos os atos eleitorais em Portugal desde 25 de abril
de 1974: Assembleia Constituinte, legislativas, presidenciais, autárquicas (câmara municipal,
assembleia municipal e assembleia de freguesia), europeias, regionais dos Açores e da Madeira e
referendos nacionais. Para cada ato: resultados por território ao maior detalhe disponível, listas,
candidatos e eleitos, sempre com a indicação da fonte.

> **Estado:** estão carregados e validados os 86 atos gerais: as catorze eleições autárquicas
> (1976 a 2025), a Assembleia Constituinte de 1975, as legislativas de 1976 a 2025, as presidenciais
> de 1976 a 2026, as europeias de 1987 a 2024, as regionais da Madeira e dos Açores
> (1976 a 2025) e os referendos nacionais de 1998 e 2007. Quase todos vêm do apuramento provisório do SGMAI;
> as regionais anteriores a 2007 (Madeira) e a 2024 (Açores) vêm dos mapas oficiais e de um livro da
> CNE, só até ao círculo;
> as autárquicas de 2005 a 2025 têm também o mapa oficial da CNE, com os eleitos, as
> dezoito legislativas o quadro definitivo da CNE por círculo eleitoral e os referendos o mapa
> oficial nacional. As europeias desde 1999 e todas as presidenciais têm o total nacional
> definitivo, e os deputados eleitos estão carregados desde 1976 (Assembleia da República e
> regiões autónomas) e 1987 (Parlamento Europeu). Os da Assembleia de 1976 a 1995 são uma
> transcrição de mapas que são imagens, marcada nome a nome
> ([ADR 0032](docs/adr/0032-deputados-transcritos-dos-mapas.md)); entram na próxima versão dos dados. Quinze atos de 2015 a 2025 têm as listas de candidatos dos sítios de
> resultados do SGMAI, e as legislativas de 2002 e 2005 as dos círculos da emigração
> ([relatórios de qualidade](docs/quality/README.md)). Os resultados dos 86 atos estão publicados na
> [versão 0.6.0](https://github.com/nunoz/eleicoes-pt/releases/tag/v0.6.0); o sítio de consulta
> está em <https://nunoz.github.io/eleicoes-pt/>. As listas de candidatos e de eleitos estão no
> sítio e num arquivo próprio da mesma versão, por decisão do responsável
> ([ADR 0020](docs/adr/0020-publicacao-das-listas-de-candidatos.md), [dados pessoais](docs/privacy.md)).
> Nas autárquicas de 2005 a 2025 o presidente da câmara e o da junta são um campo derivado pelo
> projeto, marcado como tal ([ADR 0021](docs/adr/0021-presidentes-como-campo-derivado.md)). Os
> presidentes de câmara de 1976 a 2005 vêm da relação da CNE
> ([ADR 0027](docs/adr/0027-presidentes-de-camara-publicados-pela-cne.md)).
> A cobertura e as lacunas conhecidas estão em [docs/coverage.md](docs/coverage.md) e o
> estado de cada objetivo em [docs/quality/objectives.md](docs/quality/objectives.md).

## Princípios

- **Fontes oficiais primeiro.** Secretaria-Geral do Ministério da Administração Interna, Comissão
  Nacional de Eleições, Diário da República, Instituto Nacional de Estatística e Direção-Geral do
  Território. Uma fonte não oficial só entra onde não exista alternativa, e fica assinalada.
- **Nada é inventado.** O que as fontes não publicam fica documentado como lacuna.
- **Proveniência em cada linha.** Cada valor indica a fonte, o ficheiro e o local de onde veio, e se
  é apuramento provisório ou resultado definitivo.
- **Dados pessoais com contenção.** Publicam-se apenas os nomes e campos que as fontes oficiais
  publicam. Ver [docs/privacy.md](docs/privacy.md).

## Documentação

| Documento | Conteúdo |
|---|---|
| [docs/coverage.md](docs/coverage.md) | Matriz de cobertura por ato e lacunas |
| [docs/sources.md](docs/sources.md) | Inventário das fontes |
| [docs/roadmap.md](docs/roadmap.md) | Fases e critérios de aceitação |
| [docs/adr/](docs/adr/README.md) | Decisões de arquitetura, licenças e dados pessoais |
| [docs/privacy.md](docs/privacy.md) | Tratamento de dados pessoais e exercício de direitos |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Como contribuir e como reportar um erro nos dados |

## Sítio e descargas

O sítio de consulta é estático e é escrito pelo próprio pacote a partir das tabelas processadas
([ADR 0013](docs/adr/0013-sitio-estatico-em-python.md),
[ADR 0015](docs/adr/0015-consulta-com-filtros-no-navegador.md)): uma página por ato; uma consulta com
filtros por eleição, ato, órgão e território até à freguesia, com indicadores, tabelas ordenáveis,
evolução entre atos em gráfico e descarga em CSV; as listas e os eleitos de cada território
([ADR 0016](docs/adr/0016-listas-e-eleitos-por-territorio.md)); mapas por distrito, concelho e
freguesia com os limites da CAOP, da Direção-Geral do Território
([ADR 0017](docs/adr/0017-mapas-com-a-caop.md)); pesquisa de territórios, partidos e
candidatos com filtros; uma pesquisa global de eleições, territórios e partidos
([ADR 0024](docs/adr/0024-organizacao-pesquisa-e-tema-do-sitio.md)); e a fonte junto de cada tabela. Está publicado em
<https://nunoz.github.io/eleicoes-pt/>. Com os dados construídos em local:

```bash
uv run just geo
```

```bash
uv run just site
```

O primeiro comando descarrega os limites (284 MB) e só é preciso para os mapas; sem ele o sítio
constrói-se sem o separador «Mapa».

```bash
uv run just serve
```

Cada versão dos dados sai como um arquivo com os resultados de todos os atos em Parquet e CSV, o
manifesto das fontes e as somas de verificação (`uv run just export <versão>`). As listas de
candidatos ficam num arquivo à parte, que só é publicado quando estiverem cumpridas as condições de
[docs/privacy.md](docs/privacy.md).

## Desenvolvimento

Requisitos: [uv](https://docs.astral.sh/uv/) e [gitleaks](https://github.com/gitleaks/gitleaks).

```bash
uv sync
```

```bash
uv run just check
```

`just check` corre a análise estática, a verificação de tipos, os testes, a procura de segredos e a
verificação de licenças. É a mesma verificação que a integração contínua executa.

Os ficheiros em bruto das fontes não fazem parte do repositório. O ficheiro `data/manifest.yaml`
regista de onde veio cada um, quando foi consultado e a respetiva soma de verificação.

## Licenças

- **Código:** [MIT](LICENSE).
- **Dados compilados e acrescentos do projeto:** CC BY 4.0, com atribuição por fonte e sem conceder
  quaisquer direitos sobre dados pessoais. Ver
  [docs/adr/0003-licencas.md](docs/adr/0003-licencas.md).
- **Limites administrativos:** derivados da Carta Administrativa Oficial de Portugal, Direção-Geral
  do Território, CC BY 4.0.

## Como citar

Ver [CITATION.cff](CITATION.cff).

---

## English

**eleicoes-pt** is an open dataset of every Portuguese election since 25 April 1974: the 1975
Constituent Assembly, parliamentary, presidential, local (municipal council, municipal assembly and
parish assembly), European and regional (Azores and Madeira) elections, and national referendums.
For each one it aims to provide results at the finest territorial level available, lists, candidates
and elected people, always with the source stated.

**Status:** all 86 general acts are loaded and validated. The results of all 86 are published as
[release 0.6.0](https://github.com/nunoz/eleicoes-pt/releases/tag/v0.6.0) and the website is at
<https://nunoz.github.io/eleicoes-pt/>; candidate lists are on the website and in an archive of
their own, by the owner's decision ([ADR 0020](docs/adr/0020-publicacao-das-listas-de-candidatos.md)). Coverage and known gaps are in [docs/coverage.md](docs/coverage.md).

- Official sources come first; nothing is invented; every row carries its provenance.
- Documentation and the website are written in European Portuguese. Code, comments and commit
  messages are in British English, and domain terms (`concelho`, `freguesia`, `lista`) keep their
  Portuguese names.
- Code is released under the [MIT licence](LICENSE). The compiled data is released under
  CC BY 4.0, with per-source attribution and no grant of rights over personal data.

To work on the code you need `uv` and `gitleaks`; run `uv sync` and then `uv run just check`.
