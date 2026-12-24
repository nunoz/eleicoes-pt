# 0007 — Ligação ao território e regras de validação

Estado: aceite (2026-12-24)

## Contexto

O piloto (autárquicas de 2017 e 2021) cruzou pela primeira vez duas fontes oficiais com a lista de
território do INE e mostrou três coisas que o ADR 0002 não resolvia:

- os códigos impressos no mapa oficial da CNE têm erros pontuais (linhas de Aljustrel com códigos de
  distrito em 2017; uniões de Barcelos com códigos numéricos em duas tabelas de 2021);
- os nomes diferem entre fontes na grafia («Feira» e «Santa Maria da Feira», abreviaturas do SGMAI,
  «União das freguesias de» presente ou omitido);
- as próprias fontes têm incoerências internas (mandatos diferentes do método de Hondt, eleitos em
  número diferente dos mandatos, siglas que mudam entre tabelas do mesmo mapa).

Era preciso decidir como se liga uma linha a um território sem inventar códigos e o que faz o
pipeline perante uma incoerência da fonte.

## Decisão

**Lista de referência.** A tabela `territorio` de um ato vem da lista oficial do INE em vigor nessa
data. Os códigos do INE são mantidos e completados com zeros até seis caracteres (`0101` passa a
`010100`), que é a forma impressa pelas fontes eleitorais. País e regiões autónomas, que não têm
código nessa lista, usam o sistema `APP`: `PT`, `PT-20` (Açores) e `PT-30` (Madeira).

**Ligação de uma linha.**

1. O código impresso é aceite se existir na lista, ao nível certo e debaixo do pai certo (a
   freguesia tem de pertencer ao concelho indicado na linha). Se o nome impresso for diferente do
   de referência, o código prevalece e a diferença fica registada.
2. Se o código não for válido, a linha liga-se **pelo nome**, dentro do pai, e só se o nome
   corresponder a um único território. A ligação fica registada com `metodo = nome`.
3. Se o código for válido mas o nome for o de outro território do mesmo concelho, ou se o nome não
   identificar um único território, **a construção falha**. Nunca se escolhe por aproximação.
4. Os nomes comparam-se sem acentos, maiúsculas nem pontuação, e sem o prefixo «União das
   freguesias de» nem o sufixo de região («(R.A.M.)»).

Cada ligação fica em `territorio_alias`, com o código e o nome tal como a fonte os imprime.

**O que os analisadores não fazem.** Não reconciliam tabelas da mesma fonte, não corrigem siglas, não
calculam totais que a fonte não publica (o mapa da CNE não dá o total de mandatos de um órgão; o
campo fica vazio) e não escolhem entre fontes.

**Validação.** Três gravidades:

- **erro** — falha do pipeline: chaves repetidas, linha sem `fonte_id` ou `fonte_local`, território
  desconhecido, cobertura diferente da esperada para o ato, coluna pessoal não permitida. Reprova o
  ato.
- **aviso** — a fonte não cumpre uma regra ou contradiz-se: somas que não fecham, mandatos
  diferentes do método de Hondt sem nota, eleitos em número diferente dos mandatos. Os valores são
  publicados como a fonte os dá e cada caso é listado no relatório de `docs/quality/`.
- **info** — diferenças entre provisório e definitivo, ligações feitas pelo nome, exceções que a
  própria fonte anota.

Uma correção a um valor de uma fonte só entra por `data/overrides/`, com origem e motivo (regra já
fixada no ADR 0004); a validação não corrige nada.

## Consequências

- Nenhum código é inventado e toda a ligação por nome é auditável.
- Um erro novo numa fonte trava a construção em vez de produzir uma linha errada; resolve-se com uma
  regra nova ou com um override documentado.
- O relatório de qualidade de cada ato expõe os erros das fontes oficiais; quem usa os dados vê-os
  junto dos valores.
- O portão da Fase 2 («mandatos = método de Hondt») lê-se como «ou diferença listada»: em 2017 há
  duas diferenças, ambas anotadas pela CNE; em 2021 há onze, quatro anotadas.

## Alternativas consideradas

- **Confiar sempre no código impresso**: carregaria as freguesias de Aljustrel de 2017 como
  distritos.
- **Ligar sempre pelo nome**: falha nos nomes com grafias diferentes e em freguesias homónimas.
- **Corrigir automaticamente as incoerências** (por exemplo recalcular mandatos): substituiria o
  dado oficial por um valor calculado, contra a regra de nunca inventar dados.

## Adenda (2026-12-24)

A regra 3 da «Ligação de uma linha» foi substituída pelo
[ADR 0008](0008-territorio-ao-longo-do-tempo.md): quando o código é de um território e o nome é de
outro do mesmo pai, prevalece o nome. As linhas passam a ser ligadas em conjunto, por nível.

## Adenda (2026-12-24): validação por órgão

Com a Constituinte e as legislativas, as regras passam a depender do órgão:

- **Níveis contados**: concelho para CM e AM, freguesia para AF, concelho e freguesia para AC e AR.
  A verificação de cobertura compara o número de territórios desses níveis com o esperado.
- **Níveis em que se atribuem mandatos**: os mesmos nas autárquicas; distrito e região para AC e
  AR. Só aí se compara com o método de Hondt.
- Um total que a fonte dá para vários círculos (os Açores em 1975 e 1976) não é comparado com o
  método; fica listado em `dhondt-varios-circulos`.
- `soma-mandatos` (aviso): total de mandatos de uma linha diferente da soma dos mandatos das listas.
- `fonte-por-ler` (aviso): ficheiro do ato catalogado e ainda sem leitor; os seus resultados não
  estão carregados.
- Uma fonte que não diga que apuramento publica fica com o da regra do ADR 0004 (as folhas do SGMAI
  são provisórias) e uma nota em `fonte_nota` a dizê-lo.

## Adenda (2026-12-24): correções manuais

Os mapas oficiais de 2013 e 2025 têm linhas que não se conseguem ler como estão impressas (votos em
colunas que nenhuma sigla explica) e um bloco de eleitos com o nome e o código de outra freguesia.
O leitor continua a falhar nesses casos; o que muda é que uma correção versionada pode dizer-lhe o
que fazer. Fica fixado o que uma correção pode ser:

- **Vive em `data/overrides/<ato>.yaml`**, com a fonte, o motivo e a evidência; o motivo é
  publicado com a linha, em `fonte_nota`, e o relatório de qualidade mostra-o.
- **Nunca fornece um valor.** Há dois tipos: `linhas_sem_votos` (os votos por lista de uma linha
  não são carregados; a afluência e os eleitos mantêm-se) e `blocos_de_eleitos` (um bloco de nomes
  pertence a uma linha que a fonte identifica de outra forma). Transcrever valores de outra fonte
  oficial seria uma fonte nova, com o seu próprio `fonte_id`, e não uma correção.
- **É verificada contra a fonte em cada construção.** Uma correção para uma linha que não existe,
  que já se lê sem ela, ou para um ficheiro que o ato não usa faz falhar a construção.
- Tabelas do mesmo mapa que dão nomes diferentes ao mesmo território são ligadas pelo código só
  quando o órgão, o concelho e o código coincidem e não sobra outra linha por ligar; fica uma nota.
