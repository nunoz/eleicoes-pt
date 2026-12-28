# data

Só quatro coisas desta pasta estão no repositório:

| Caminho | Conteúdo |
|---|---|
| `manifest.yaml` | registo de cada ficheiro de origem: endereço, data de consulta, tamanho, `sha256`, fonte |
| `overrides/` | correções manuais, cada uma com a fonte oficial e a justificação: um ficheiro por ato e `pessoas.yaml` para ligações e separações revistas entre candidaturas (só identificadores de candidatura; o motivo e a evidência não levam nomes de pessoas) |
| `transcricoes/` | o que um mapa oficial que é imagem imprime, transcrito pelo projeto, com a página e o `sha256` do ficheiro lido ([ADR 0031](../docs/adr/0031-totais-transcritos-das-presidenciais.md), [ADR 0032](../docs/adr/0032-deputados-transcritos-dos-mapas.md)); inclui nomes de eleitos |
| `README.md` | este ficheiro |

O resto fica apenas na máquina de quem corre o pipeline:

| Caminho | Conteúdo |
|---|---|
| `raw/` | ficheiros tal como obtidos das fontes; não são redistribuídos |
| `interim/` | resultados intermédios |
| `processed/` | tabelas finais em Parquet; as de resultados são publicadas como Release no GitHub (`just export`), as de candidaturas e `_pessoas/` (ligação de candidaturas entre atos) só quando cumpridas as condições de [docs/privacy.md](../docs/privacy.md) |
| `overrides/supressao.yaml` | nomes retirados a pedido dos titulares; sensível, nunca versionado ([docs/privacy.md](../docs/privacy.md)) |

As razões estão em [docs/adr/0005-armazenamento-e-distribuicao.md](../docs/adr/0005-armazenamento-e-distribuicao.md).
