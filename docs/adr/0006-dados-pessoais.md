# ADR 0006 — Dados pessoais de candidatos e eleitos

Estado: aceite (2026-12-24)

Este registo descreve as escolhas do projeto e os textos em que se apoiam. Não é aconselhamento
jurídico.

## Contexto

O projeto publica nomes de candidatos e de eleitos. Um nome associado a uma lista revela, ou pelo menos
indica, uma opinião política, pelo que deve ser tratado como categoria especial de dados (RGPD,
art. 9.º; acórdão do TJUE no processo C-184/20). A lei eleitoral prevê a publicidade das listas para
o processo eleitoral e a publicação permanente dos **eleitos** no mapa oficial (Lei Orgânica
n.º 1/2001, art. 154.º; Lei n.º 14/79, art. 115.º). Não cria um dever de publicação permanente dos
candidatos não eleitos. Em 2011 a própria CNE deliberou pedir autorização à CNPD para publicar em
linha os candidatos não eleitos até ao fim do mandato; o desfecho não foi apurado.

O responsável decidiu publicar tudo o que as fontes oficiais publicam e ligar a mesma pessoa entre
atos. Essa ligação cria informação que nenhuma fonte publicou (percursos políticos) e arrisca
confundir homónimos; é o ponto de maior risco do projeto.

## Decisão

- **Bases:** interesse legítimo no acesso público ao registo histórico das eleições (art. 6.º, n.º 1,
  alínea f)) e dados manifestamente tornados públicos pelo titular ao aceitar a candidatura
  (art. 9.º, n.º 2, alínea e)).
- **Campos publicados:** nome como publicado, ato, órgão, território ou círculo, lista, posição,
  efetivo ou suplente, eleito. **Nunca:** número de identificação, morada, filiação, idade,
  naturalidade, profissão, fotografia ou contactos, mesmo que a fonte os traga. São descartados na
  ingestão.
- **Sem enriquecimento:** nenhuma biografia, rede social ou identificador externo.
- **Ligação entre atos (`pessoa`):**
  - só com evidência forte: mesmo nome normalizado **e** contexto compatível (território, família de
    listas, datas plausíveis), ou revisão manual; nunca apenas pelo nome;
  - cada ligação guarda método e confiança, e é apresentada como inferência do projeto;
  - em caso de dúvida não se liga;
  - ligações e separações manuais vivem em `data/overrides/`, versionadas;
  - não se produzem classificações, pontuações nem previsões sobre pessoas.
- **Site:** páginas de pessoa com `noindex` e fora do mapa do site; sem cookies nem analítica.
- **Oposição e apagamento:** uma lista de supressão é aplicada em todas as construções, para que uma
  remoção sobreviva a novas ingestões. A lista é ela própria sensível e fica fora do repositório
  público. Uma remoção obriga a substituir os ficheiros das Releases afetadas.
- **Contacto:** canal privado (endereço dedicado), nunca issues públicas. Resposta no prazo de um mês
  (art. 12.º, n.º 3).
- **Informação aos titulares:** `docs/privacy.md` publica responsável, finalidades, bases, categorias,
  fontes, direitos e forma de os exercer (art. 14.º, n.º 5, alínea b)).
- **Reutilização:** o `README` dos dados avisa que quem reutiliza os nomes é responsável autónomo
  pelo tratamento.

## Antes de publicar o site (a cargo do responsável)

Estes passos não são automatizáveis e ficam como condição da publicação:

1. indicar o endereço de contacto privado e a identidade do responsável em `docs/privacy.md`;
2. escrever a avaliação de impacto (art. 35.º) e o teste de ponderação do interesse legítimo;
3. obter a Deliberação n.º 660/2011 da CNPD e o desfecho do pedido da CNE de 2011;
4. decidir, com apoio jurídico se possível, se os candidatos não eleitos de atos antigos e a ligação
   entre atos se mantêm tal como decididos.

## Consequências

- O conjunto de dados pode ser construído e validado sem publicação; o repositório público contém
  código, documentação e amostras de teste, e os dados com nomes só saem numa Release.
- A ligação entre pessoas cobre menos casos do que um emparelhamento agressivo, de propósito.
- O histórico do Git não permite apagar: por isso nenhum ficheiro com nomes além das amostras de
  teste é versionado.

## Alternativas consideradas

- **Só eleitos nas eleições locais:** menor exposição e base legal mais firme; rejeitada pelo
  responsável em favor do conjunto completo.
- **Sem entidade `pessoa`:** elimina o risco de perfilagem e de homonímia; rejeitada pelo
  responsável, mitigada pelas regras acima.

## Adenda (2026-12-24)

As amostras de teste em `tests/fixtures/` são cortes dos ficheiros reais, mas os **nomes de eleitos
são substituídos por nomes fictícios** (`PESSOA FICTICIA 0001`) antes de entrarem no repositório. O
histórico do git não permite retificar nem apagar, por isso nenhum nome real fica versionado. Os
relatórios em `docs/quality/` também não contêm nomes de pessoas.

## Adenda (2026-12-28)

O ponto anterior e a última consequência deixaram de valer para `data/transcricoes/`: por decisão do responsável,
os candidatos às presidenciais de 1976 a 1991 ([ADR 0031](0031-totais-transcritos-das-presidenciais.md)) e os
deputados eleitos de 1976 a 1995 ([ADR 0032](0032-deputados-transcritos-dos-mapas.md)) estão no repositório com o
nome real. As amostras de teste e os relatórios continuam sem nomes.
