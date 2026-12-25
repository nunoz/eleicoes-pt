# ADR 0013 — Sítio estático gerado pelo pacote Python

Estado: aceite (2026-12-25). Substitui o ponto «Site» do [ADR 0001](0001-stack.md).

## Contexto

O ADR 0001 previa Astro em TypeScript, consulta no navegador com DuckDB-WASM sobre Parquet, MapLibre e
Pagefind, e deixava o detalhe para o arranque da Fase 4. Com os dados carregados, as contas são outras:

- o conjunto tem 66 atos, cerca de 350 mil resultados por território e 180 mil candidaturas; cabe em
  documentos JSON pequenos, cortados por ato, órgão e distrito;
- DuckDB-WASM são dezenas de megabytes de código para descarregar antes da primeira consulta, e ou vem
  de uma rede de distribuição de terceiros ou obriga a servir ficheiros `.wasm` grandes;
- Astro, MapLibre e Pagefind trazem uma segunda cadeia de ferramentas (Node, pnpm, centenas de
  pacotes) para auditar, fixar e atualizar, num projeto de uma só pessoa cuja integração contínua deve
  gastar o mínimo;
- o sítio tem de dizer exatamente o que o conjunto de dados diz, com a fonte junto de cada resultado.
  Gerá-lo com o mesmo pacote que constrói os dados evita uma segunda leitura das tabelas noutra
  linguagem.

## Decisão

1. **O sítio é escrito por `eleicoes-pt site`** (`src/eleicoes_pt/sitio/`), a partir das tabelas
   processadas e dos documentos em `docs/`. Sai para `site/dist/`, fora do git. Não há Node, nem
   empacotador, nem dependências novas: HTML escrito com texto sempre escapado, uma folha de estilos e
   um script (módulo ES) sem bibliotecas.
2. **Páginas estáticas com conteúdo real sem JavaScript:** uma por ato (resultado mais abrangente de
   cada órgão, com a fonte de cada tabela e o quadro «que fonte dá o quê»), lista de atos, fontes,
   cobertura, qualidade (os relatórios de `docs/quality/`), privacidade e «sobre».
3. **Consulta por território com JSON pequeno:** por ato e órgão, um documento com o topo da árvore
   de territórios e um por distrito, região ou continente, com tudo o que está abaixo. O script
   percorre a árvore, e cada linha traz a fonte de onde veio. Para país, regiões, distritos, ilhas e
   concelhos há um documento de histórico com todos os atos.
4. **Pesquisa sem índice externo:** territórios (um índice único), siglas de partidos e listas, e
   candidatos. O índice de candidatos é cortado pelas duas primeiras letras do último apelido.
5. **Dados pessoais** (ADR 0006, ADR 0011):
   - a página de candidatos leva `noindex, nofollow`; fica aberta aos motores de busca para que
     leiam essa indicação, e o `robots.txt` exclui só os ficheiros de nomes (`dados/pessoas/`);
   - nenhum nome das listas de candidatos é escrito em páginas HTML, só nos ficheiros que a
     pesquisa lê, que trazem apenas nome, ato, órgão, território, lista, posição, efetivo ou
     suplente, eleito, a fonte da linha e o método de ligação;
   - o formulário de pesquisa de candidatos só fica ativo com o script, para que um nome escrito
     nunca seja enviado ao servidor no endereço;
   - a lista de supressão é aplicada na construção dos atos; o comando recusa escrever o sítio se
     um ato ainda tiver um nome que a lista retira (ato construído antes de a lista mudar);
   - `eleicoes-pt site --sem-pessoas` constrói o sítio sem as listas de candidatos;
   - **exceção:** os candidatos à Presidência da República são as opções de voto desses atos.
     Os nomes fazem parte dos resultados oficiais, aparecem nas páginas dos atos e nos documentos
     de resultados, com ou sem `--sem-pessoas`, e a lista de supressão não os abrange.
6. **Segurança:** política de conteúdo `default-src 'none'` com scripts, estilos e pedidos só da
   própria origem; sem scripts nem estilos em linha, sem recursos de terceiros, sem cookies, sem
   analítica; `referrer` desligado; o script escreve na página só como texto (`textContent`). Os
   nomes de ficheiros gerados a partir de identificadores são validados contra um padrão fechado e
   os endereços das fontes têm de ser `https`. O sítio é escrito numa pasta ao lado e trocado no
   fim: uma execução falhada deixa o sítio anterior intacto. A pasta de saída só é limpa se tiver
   sido escrita por este comando e não for um repositório nem contiver os dados ou a documentação.
7. **Reprodutível:** os mesmos dados dão os mesmos bytes. Os testes verificam HTML bem formado,
   `lang="pt-PT"`, ligações internas válidas, a fonte junto de cada tabela de resultados e a ausência
   de marcação perigosa.
8. **Publicação** continua a ser manual e só com autorização expressa do dono do repositório.

## Consequências

- Sem mapas nesta versão: ficam como lacuna do sítio. Podem entrar mais tarde como SVG gerado a partir
  da CAOP, sem biblioteca de mapas.
- Sem consultas livres em SQL no navegador. Quem as quer usa os Parquet da versão publicada, que é o
  formato canónico.
- O sítio completo pesa cerca de 100 MB em ficheiros pequenos (um terço são os ficheiros de
  candidatos); cada página carrega só os documentos de que precisa, no máximo algumas centenas de KB.
- O `robots.txt` só vale na raiz de um domínio. Publicado como página de projeto
  (`…github.io/eleicoes-pt/`), os ficheiros de nomes ficam sem essa exclusão, e o alojamento não
  permite cabeçalhos `X-Robots-Tag`: é mais uma razão para publicar em domínio próprio ou sem as
  listas de candidatos, decisão que cabe ao responsável (ADR 0006).
- A medição com Lighthouse e axe prevista no plano não corre na integração contínua; as verificações
  de estrutura e de acessibilidade básica estão nos testes e a revisão manual fica registada em
  `docs/quality/objectives.md`.

## Alternativas consideradas

- **Astro + DuckDB-WASM + MapLibre + Pagefind (ADR 0001):** mais capaz, mas com uma cadeia de
  ferramentas e um peso de página desproporcionados para este volume.
- **Gerador estático genérico (MkDocs, Pelican, Jinja2):** uma dependência nova para pouco: as páginas
  são poucas e de estrutura fixa.
- **Datasette Lite:** bom para exploração livre, mas carrega Python em WASM a partir de terceiros e não
  permite controlar a apresentação das fontes.
