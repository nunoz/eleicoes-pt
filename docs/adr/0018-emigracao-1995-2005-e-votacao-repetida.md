# 0018 — Emigração de 1995 a 2005 e votação repetida de 2022

Estado: aceite (2026-12-25). Acrescenta ao [ADR 0009](0009-estrangeiro-circulos-e-opcoes.md) (níveis
do estrangeiro), ao [ADR 0010](0010-definitivo-por-circulo.md) (precedência entre fontes) e ao
[ADR 0007](0007-territorio-e-validacao.md) (regras de validação). Não substitui nenhum.

## Contexto

Cinco ficheiros oficiais do SGMAI estavam descarregados, catalogados e por ler:

- **Legislativas de 1995, 1999, 2002 e 2005.** As folhas desses atos só têm o território nacional.
  O voto dos dois círculos da emigração vem num ficheiro à parte, por continente, país e consulado,
  em dois formatos: uma folha única com códigos em 1995; folhas por continente, sem códigos, de 1999
  a 2005. Até aqui, desses atos só existiam os dois círculos, pelo quadro definitivo da CNE.
- **Legislativas de 2022.** A votação no círculo da Europa foi repetida em março. O SGMAI publicou
  um segundo ficheiro, igual ao de 30 de janeiro no formato, em que as folhas global, de países e
  de consulados têm no título «Repetição Círculo da Europa» e as restantes mantêm o título de
  janeiro. Em `resultado`, os países e consulados da Europa mostravam os números de janeiro
  (193 349 votantes no círculo, contra 110 182 no apuramento definitivo).

## Decisão

1. **Leitor próprio** (`sgmai_estrangeiro`) para os dois formatos de 1995 a 2005. Lê inscritos,
   votantes, brancos, nulos, votos por lista e, nas linhas dos círculos, mandatos por lista. As
   percentagens não são lidas. Como os outros leitores, falha perante uma disposição inesperada.
2. **Códigos.** Em 1995 o código da linha são os quatro códigos impressos (círculo, continente,
   país, consulado), em seis caracteres. De 1999 a 2005 as folhas não numeram nada: cada linha
   recebe um código da mesma forma, com os dois caracteres que a folha de 1995 dá ao continente e a
   posição do país na sua folha e do consulado no seu país. Estes códigos não significam nada fora
   do ato (como os dos círculos lidos dos mapas regionais, [ADR 0014](0014-regionais-dos-mapas-e-do-livro-da-cne.md)).
3. **Níveis e hierarquia.** Círculos e continentes ficam no nível `continente`, como prevê o
   ADR 0009. O primeiro carácter do código é o círculo: um continente que não é um círculo (África,
   América, Ásia e Oceânia) fica debaixo de «Fora da Europa»; um país fica debaixo do seu continente
   ou, na Europa, que não tem linha de continente, debaixo do círculo; um consulado, do seu país.
   A regra `sem-definitivo` deixa de fora um `continente` cujo pai é do mesmo nível: é parte de um
   círculo, não um círculo, e o quadro da CNE não o tem.
4. **Nomes.** Um círculo ou continente é nomeado sem a palavra que diz o que é («CIRCULO EUROPA»,
   «Círculo da Europa» e «CONTINENTE ÁFRICA» são «EUROPA», «Europa» e «ÁFRICA»), para que o quadro
   da CNE e o ficheiro do SGMAI liguem ao mesmo território. Os restantes nomes ficam como impressos.
5. **Data do ato.** A folha de 1995 não imprime data nem ano: a ligação ao ato vem do endereço e da
   soma de controlo no manifesto, e a fonte leva uma nota a dizê-lo. De 1999 a 2005 o ano vem do
   título da folha `TOTAL` e é verificado. No ficheiro de 1999 as folhas dos continentes têm no
   título «2002»: fica uma nota por folha, e a leitura só segue porque as listas de cada folha são
   as do seu círculo na folha `TOTAL` e o total da folha da Europa é igual ao do círculo.
6. **Folhas que não são lidas**: mesas de voto, cadernos eleitorais, observações e candidatos. A
   fonte leva uma nota com os nomes dessas folhas. As folhas «Candidatos» de 2002 e 2005 trazem as
   listas dos dois círculos da emigração; são uma fonte oficial de candidatos ainda não carregada
   (ver `docs/coverage.md`) e nada delas é lido aqui.
7. **Ficheiro da votação repetida.** Do segundo ficheiro de 2022 só se leem as folhas cujo título
   diz «Repetição»; as outras são as de janeiro e pertencem ao primeiro ficheiro. Entre duas fontes
   do mesmo apuramento, a da votação repetida substitui a anterior nos níveis que traz (total,
   estrangeiro, círculos, países e consulados): em `resultado` ficam as suas linhas; as de janeiro
   continuam em `resultado_fonte`, lado a lado, com a sua fonte. Uma linha de janeiro, num desses
   níveis, de um território que o segundo ficheiro não tem não é resultado: fica só em
   `resultado_fonte` e é listada pela regra nova `fonte-substituida`.
8. **Mesmo código, outro nome.** O segundo ficheiro agrupa os consulados de outra maneira: `810899`
   é «Restantes Postos Consulares da Espanha» em janeiro e «Postos Consulares de Espanha» em março.
   Não é o mesmo território. Numa fonte que substitui outra, um código que o ato já usa com outro
   nome dá um território próprio, com o código impresso e o identificador terminado em `-R`
   (`SG-E810899-R`). Em qualquer outra fonte, um código com dois nomes continua a ser um erro.
9. **Soma dos círculos.** As regras `soma-circulos` e `soma-circulos-listas` só comparam o total de
   uma fonte com a soma dos seus círculos quando a fonte tem círculos do território nacional. O
   ficheiro da repetição traz o total e só os círculos da emigração.

## Consequências

- As legislativas de 1995 a 2005 passam a ter o estrangeiro por continente, país e consulado:
  5 continentes e círculos em cada ato; 13, 12, 12 e 11 países; 17 consulados em cada um. Os dois
  círculos continuam a valer pelo quadro definitivo da CNE; o resto vem do ficheiro do SGMAI, como
  apuramento provisório.
- Em 2022, o estrangeiro passa a mostrar a votação repetida: 109 350 votantes na Europa no ficheiro
  do SGMAI, 110 182 no definitivo. Cinco linhas de janeiro ficam só em `resultado_fonte`: Barcelona,
  Madrid, «Restantes Postos Consulares da Espanha», Países Baixos e Haia, que o segundo ficheiro
  junta em «Postos Consulares de Espanha» e em «Restantes Países da Europa».
- Nenhum ato fica com ficheiros de resultados catalogados e por ler.
- Os territórios do estrangeiro continuam a não ter correspondência entre atos.

## Alternativas rejeitadas

- **Um nível novo para os continentes dentro de um círculo.** O ADR 0009 já põe continentes e
  círculos da emigração no mesmo nível; a hierarquia chega para os distinguir.
- **Ligar pelo código a linha de março com outro nome.** Poria os números de toda a Espanha num
  território chamado «Restantes Postos Consulares».
- **Deixar as linhas de janeiro como resultado onde março não tem linha.** Mostraria, ao lado da
  votação repetida, números de uma votação que deixou de valer.
- **Adivinhar o ano da folha de 1995** pelas listas concorrentes. Não é o que a fonte diz.

## Adenda (2026-12-26)

As folhas «Candidatos» de 2002 e 2005 passam a ser lidas; o ponto 6 fica sem efeito nessa parte.

- **Formato.** Uma coluna por círculo, com o título na primeira linha com texto. Ao longo da coluna,
  «Candidatos Efectivos:» e «Candidatos Suplentes:» abrem as duas secções de uma lista; qualquer
  outra célula a seguir a uma célula vazia nomeia uma lista («denominação - sigla»); as restantes
  são nomes. Um formato diferente falha a construção, e nenhum erro desta folha cita uma célula,
  porque uma célula fora do sítio pode ser um nome.
- **Sigla.** É o que vem depois do último « - », tal como está escrita. As folhas escrevem algumas
  de outra forma que os resultados («BE» numa coluna e «B.E.» na outra; «P.N.R.» e «PNR»): não são
  corrigidas (ADR 0007), a fonte leva uma nota e a verificação `candidatos-sem-lista` lista as que
  não têm resultados com a mesma sigla. Essa verificação passa a abranger as fontes de resultados
  que imprimem listas inteiras.
- **Eleito.** As folhas não dizem quem foi eleito: o campo fica em branco, e a verificação
  `eleitos-mandatos` deixa de comparar os mandatos de uma fonte com nomes de que ela não diz se
  foram eleitos.
- **Território.** Os dois círculos são os que os resultados do mesmo ficheiro já definem.
- **Dados pessoais.** Só o nome, a lista, a posição e a qualidade de efetivo ou suplente (ADR 0006);
  os testes usam nomes fictícios. Um nome com mais de 200 caracteres falha a construção. Estas
  listas, quase todas de candidatos não eleitos de atos com mais de vinte anos, são publicadas como
  as restantes, pela decisão do responsável de publicar tudo
  ([ADR 0020](0020-publicacao-das-listas-de-candidatos.md)).

São 76 candidaturas em 2002 (19 listas) e 68 em 2005 (17 listas), todas com dois efetivos e dois
suplentes.
