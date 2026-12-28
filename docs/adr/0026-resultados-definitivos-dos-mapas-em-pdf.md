# 0026 — Resultados definitivos dos mapas oficiais em PDF

Estado: aceite (2026-12-28). Lê os quadros de resultados que o
[ADR 0023](0023-eleitos-de-um-mapa-impresso-em-colunas.md) deixou por ler no mapa das autárquicas de
2009, e os do mapa de 2005 que o [ADR 0022](0022-eleitos-de-um-mapa-que-so-da-nomes.md) não lia. Revê o
ponto 8 do primeiro e os pontos 1 e 7 do segundo («nada é derivado desta fonte») e acrescenta dois tipos
de correção manual aos do [ADR 0007](0007-territorio-e-validacao.md), do
[ADR 0022](0022-eleitos-de-um-mapa-que-so-da-nomes.md) e do ADR 0023. Não altera a regra do
[ADR 0021](0021-presidentes-como-campo-derivado.md).

## Contexto

O Mapa Oficial n.º 1-A/2010 traz, para cada distrito e antes da relação dos eleitos, o quadro I
(inscritos, votantes, brancos, nulos e votos de cada lista) e o quadro II (percentagem e mandatos de
cada lista); no fim, um anexo diz que coligações e grupos de cidadãos são, em cada linha, as colunas
`[A]`, `[B]` e `[C]`. Até aqui os resultados de 2009 eram só os do escrutínio provisório, sem o nome
dos grupos de cidadãos.

O que o estudo do ficheiro mostrou:

- uma lista que não concorreu tem a célula em branco, e o texto corrido perde-a: só a posição de cada
  número diz de que coluna é;
- as colunas mudam de sítio de distrito para distrito, mas cada número está centrado no título da
  sua coluna;
- **os quadros são coerentes**: nas 4 732 linhas com votação, os votos, os brancos e os nulos somam os
  votantes. O próprio mapa avisa que corrigiu pela soma alguns totais de votantes da ata;
- em três linhas duas listas partilham uma coluna, uma por baixo da outra;
- **em 52 linhas os votos de uma coligação estão impressos na coluna PCP-PEV**, a do lado, e a coluna
  da coligação está vazia; noutras 6, duas colunas estão trocadas. O anexo ou a relação dos eleitos do
  próprio mapa desmentem-no;
- o mapa não tem linhas da câmara nem da assembleia municipal de Oeiras e de Sintra.

## Decisão

1. **Cada número é lido pela posição, sob o título em que está centrado.** Um número que não está sob
   nenhum título, uma coluna que falta, uma linha solta ou uma linha repetida falham a leitura.
2. **O quadro II liga-se ao quadro I pelo nome** do concelho e da freguesia, no órgão e no distrito.
   Onde os dois escrevem o nome de outra forma, serve o código impresso, **se as percentagens forem as
   dos votos** (11 linhas).
3. **As percentagens só conferem a leitura e nunca são carregadas.** As linhas em que não são as dos
   votos impressos ficam contadas e nomeadas numa nota da fonte.
4. **A sigla vem do anexo.** Onde o anexo dá uma só lista e a linha tem uma só coluna por explicar, é
   a mesma, ainda que a letra seja outra (8 listas). Onde o anexo a esquece, serve a sigla da relação
   dos eleitos, se for a única que falta e se tiver tantos eleitos como a coluna tem mandatos
   (3 listas). Uma lista com denominação e sem sigla fica com a denominação (6 listas). Uma coluna com
   votos que nada no mapa explica falha a leitura.
5. **Uma correção diz de que lista é uma coluna trocada** (`colunas_trocadas` em
   `data/overrides/<ato>.yaml`): a linha, as duas colunas, o motivo e a evidência. **Só se faz onde o
   próprio mapa se contradiz**: o anexo dá a coligação e a sua coluna está vazia, ou os eleitos são da
   outra lista. A correção não fornece números: são os impressos. O leitor recusa-a se a linha não
   tiver votos nessa coluna ou se, depois dela, os mandatos não forem os dos eleitos; e recusa uma
   linha em que o anexo dê mais listas do que as que têm votos, se não houver correção.
   Onde as duas colunas têm votos, só os eleitos o podem provar: sem eles lidos, a correção falha.
   Uma diferença que só o escrutínio provisório denuncia **não se corrige**: ficam as duas leituras
   lado a lado e a verificação `provisorio-definitivo-listas`.
6. **O mapa é o apuramento definitivo** e passa a ser a linha escolhida em `resultado` onde existe; o
   provisório fica em `resultado_fonte`. Onde o mapa não tem linha, continua o provisório, com o aviso
   `sem-definitivo`.
7. **O presidente deriva-se deste mapa**, pela regra do ADR 0021 sem alteração: a mesma fonte passa a
   dar os votos e os eleitos.
8. **As linhas ligam-se ao território do cabeçalho dos eleitos**, com as regras do ADR 0022 e do
   ADR 0023; uma linha sem cabeçalho (plenários) é ligada da mesma forma.

9. **O sítio mostra o texto das notas da fonte**, e não a marca que a linha traz («nota (1)»), em
   todos os atos.

## Consequências

- Autárquicas de 2009: 4 871 linhas definitivas (306 câmaras, 306 assembleias municipais, 4 259
  freguesias, 139 delas com plenário) e 14 391 linhas de listas, com a sigla e a denominação dos grupos
  de cidadãos.
- **4 363 presidentes derivados** (299 de câmara, 4 064 de junta); três freguesias ficam por derivar
  porque o mapa escreve a sigla da lista mais votada de outra forma na relação dos eleitos.
- **Controlos**: uma ferramenta de texto independente dá os mesmos números em 4 868 das 4 871 linhas
  (as outras três são as de duas listas numa coluna); os mandatos são os do método de Hondt em todas
  as linhas menos cinco, as que o mapa assinala com «Erro na atribuição de mandatos»; e são os dos
  eleitos em todos os órgãos lidos menos seis.
- O leitor de células deixa de contar o espaço depois da última letra: um dos 86 blocos de eleitos por
  ler passou a ler-se (7 nomes). Ficam **85 por ler** e 42 217 eleitos.
- Os avisos do ato descem de 902 para 344; 308 são os mandatos dos 85 blocos por ler e das seis
  diferenças.

## O que fica como o mapa imprime

- Em doze linhas o provisório dá a outras listas números iguais ou quase iguais, e o mapa não se
  contradiz: por exemplo Fornos de Algodres e Arronches (câmara), Encarnação (Lisboa), Carvalheira e
  Covide (Terras de Bouro) e São Pedro de France (Viseu). Não se sabe qual das fontes errou.
- As siglas em minúsculas são iniciais que a CNE atribuiu a grupos de que não recolheu a sigla.

## O mapa de 2005

O Mapa Oficial n.º 1-A/2006 imprime um quadro por órgão e por território, três lado a lado, com o nome
entre duas filas de `x`, os mandatos do órgão, os inscritos, os votantes, os brancos, os nulos e, por
lista, a sigla, os votos, a percentagem e os mandatos.

1. **Cada pedaço de uma linha vai para o quadro sob o qual começa.** Uma linha comprida empurra as do
   quadro seguinte: a lista que não começa sob nenhum vai para o único quadro de cujos votantes os
   votos são a percentagem impressa. Se não houver exatamente um, a leitura falha.
2. **Todas as percentagens têm de conferir**, nas listas, nos brancos e nos nulos: um número lido no
   quadro errado falha a leitura. Um quadro incompleto, ou com uma parte repetida, também.
3. **A sigla vem sem o enchimento.** O mapa enche-a com a letra X até oito letras, e numera os grupos de
   cidadãos em romano: «IXXXXXXX» tanto pode ser I como IX. Resolvem-no os eleitos do mesmo órgão. Em
   33 listas sem eleitos nada o diz, e ficam as leituras possíveis («I ou IX»), com uma nota: não se
   escolhe nenhuma, nem pela numeração do escrutínio provisório, que é outra fonte.
4. **A denominação é a que o mapa dá por baixo dos eleitos do mesmo órgão**, e não passa de um órgão
   para outro: os números são de cada boletim de voto, e o mesmo número é de grupos diferentes em
   freguesias do mesmo concelho.
5. **As notas do mapa acompanham a linha** (votantes acima ou abaixo da soma, atribuição de mandatos,
   número de mandatos fora da lei, inscritos diferentes entre os órgãos municipais).
6. **Uma correção diz de que freguesia é um quadro impresso sob o nome de outra** (`nomes_trocados`): o
   concelho, o nome impresso, o nome certo, os inscritos impressos no quadro, se troca só os
   resultados ou também os eleitos, o motivo e a evidência. Os inscritos servem só para reconhecer o
   quadro: se a fonte for corrigida, a correção deixa de servir e a construção falha. Só se faz entre freguesias do mesmo concelho que trocam de lugar entre si, onde o
   provisório dá os mesmos votos por lista ao outro nome **e** os inscritos dos outros atos o
   confirmam. Os números não mudam, e a linha traz uma nota. São seis: quatro freguesias de Évora em
   2005 (Bacelo, Malagueira, Sé e São Pedro, Senhora da Saúde), com os eleitos, e as duas de Carreiras
   (Vila Verde) em 2009, só nos resultados. Todas as freguesias dos dois mapas foram comparadas com o
   provisório à procura de outras.

Consequências: 4 875 linhas definitivas (308 câmaras, 308 assembleias municipais, 4 259 freguesias, 124
delas com plenário) e 14 316 linhas de listas, 1 386 com denominação; **4 443 presidentes derivados**
(308 de câmara, 4 135 de junta), sem nenhum por derivar. Os mandatos de cada lista são os dos seus
eleitos em todos os órgãos menos as 36 freguesias de Fafe, de que o mapa só nomeia um eleito. Em 187
linhas os votos não somam aos votantes; o mapa assinala 156 delas e nenhuma que some. Em sete freguesias
os mandatos diferem do método de Hondt sem nota do mapa, e são os dos eleitos: ficam como estão. Os
avisos do ato passam de 249 para 298, quase todos dessas 187 linhas.
