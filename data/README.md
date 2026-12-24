# data

Só três coisas desta pasta estão no repositório:

| Caminho | Conteúdo |
|---|---|
| `manifest.yaml` | registo de cada ficheiro de origem: endereço, data de consulta, tamanho, `sha256`, fonte |
| `overrides/` | correções manuais, cada uma com a fonte oficial e a justificação: um ficheiro por ato e `pessoas.yaml` para ligações e separações revistas entre candidaturas (só identificadores de candidatura; o motivo e a evidência não levam nomes de pessoas) |
| `README.md` | este ficheiro |

O resto fica apenas na máquina de quem corre o pipeline:

| Caminho | Conteúdo |
|---|---|
| `raw/` | ficheiros tal como obtidos das fontes; não são redistribuídos |
| `interim/` | resultados intermédios |
| `processed/` | tabelas finais em Parquet, publicadas como Release no GitHub; `_pessoas/` tem a ligação de candidaturas entre atos |
| `overrides/supressao.yaml` | nomes retirados a pedido dos titulares; sensível, nunca versionado ([docs/privacy.md](../docs/privacy.md)) |

As razões estão em [docs/adr/0005-armazenamento-e-distribuicao.md](../docs/adr/0005-armazenamento-e-distribuicao.md).
