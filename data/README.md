# data

Só três coisas desta pasta estão no repositório:

| Caminho | Conteúdo |
|---|---|
| `manifest.yaml` | registo de cada ficheiro de origem: endereço, data de consulta, tamanho, `sha256`, fonte |
| `overrides/` | correções manuais, cada uma com a fonte oficial e a justificação |
| `README.md` | este ficheiro |

O resto fica apenas na máquina de quem corre o pipeline:

| Caminho | Conteúdo |
|---|---|
| `raw/` | ficheiros tal como obtidos das fontes; não são redistribuídos |
| `interim/` | resultados intermédios |
| `processed/` | tabelas finais em Parquet, publicadas como Release no GitHub |

As razões estão em [docs/adr/0005-armazenamento-e-distribuicao.md](../docs/adr/0005-armazenamento-e-distribuicao.md).
