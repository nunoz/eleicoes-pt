# 0023 — Eleitos de um mapa impresso em colunas

Estado: aceite (2026-12-26); o ponto 8 e os quadros por ler são revistos pelo
[ADR 0026](0026-resultados-definitivos-dos-mapas-em-pdf.md). Acrescenta um leitor por posição na página e um quarto tipo de correção
manual aos do [ADR 0007](0007-territorio-e-validacao.md) e do
[ADR 0022](0022-eleitos-de-um-mapa-que-so-da-nomes.md), e um modo de ligar uma freguesia ao seu
território aos do ADR 0022. Fecha o ponto «Autárquicas de 2009» do que o ADR 0022 deixou por ler. Não
altera o [ADR 0011](0011-candidaturas-e-pessoas.md) nem o
[ADR 0021](0021-presidentes-como-campo-derivado.md).

## Contexto

O mapa oficial das autárquicas de 11 de outubro de 2009 (Mapa Oficial n.º 1-A/2010, Diário da
República, 1.ª série, n.º 49, suplemento, de 11 de março de 2010) está no sítio da CNE como um único
PDF com texto, de 1 064 páginas impressas de lado. Para cada distrito traz três partes: resultados,
percentagens e mandatos e, sob «III — Eleitos», os eleitos. Cada órgão é um bloco: um cabeçalho com
um código, o concelho, a freguesia e o órgão; uma linha com a sigla de cada lista; e, por baixo de
cada sigla, os nomes dos eleitos dessa lista, uma lista por coluna. Um bloco com mais listas do que
as que cabem na largura da página continua com outra linha de siglas.

O texto corrido de uma página junta as colunas na mesma linha, sem separador: não diz onde acaba o
nome de uma lista e começa o da seguinte. Foi por isso que o ADR 0022 deixou este mapa por ler.

O que o estudo do ficheiro mostrou:

- **cada nome é desenhado onde começa a coluna da sua lista**, e um nome que não cabe na coluna
  continua na linha de baixo, recolhido 8 a 9 pontos; as palavras partem-se com hífen no fim da
  linha;
- **os códigos dos cabeçalhos têm gralhas**: 12 códigos aparecem em dois cabeçalhos do mesmo órgão
  e 7 não são do órgão do cabeçalho; nos Açores são os dos distritos de 1970;
- **os nomes dos territórios nem sempre são os da lista do ato**: 304 freguesias vêm abreviadas ou
  com outra grafia;
- **o mapa dá a cada grupo de cidadãos a sua própria sigla** (494 siglas diferentes, 2 927
  eleitos); as folhas do SGMAI de 2009 só dizem «GRUPO CIDADÃOS» com um número;
- **alguns blocos não dizem de que lista é cada nome**: onde um nome chega à coluna seguinte, o nome
  da lista seguinte vem impresso logo a seguir, sem intervalo que os separe; algumas linhas de
  siglas têm um nome ou um texto em vez de uma sigla; uma está desenhada fora do sítio;
- **faltam no mapa os blocos da câmara e da assembleia municipal de dois concelhos**: as
  assembleias de freguesia vêm logo a seguir às do concelho anterior.

## Decisão

1. **As células, pela posição** (`pdf_celulas.py`). O leitor segue os operadores de texto do
   conteúdo de cada página e a largura de cada letra na fonte, e devolve células: sequências de
   letras na mesma linha, sem intervalo maior do que uma vez e meia o corpo da letra. Cada célula
   tem a linha, o início, o fim e o texto. Só lê fontes com larguras e com as codificações
   `WinAnsi` ou `MacRoman`; texto noutra fonte sai marcado como ilegível e, se estiver na parte dos
   eleitos, falha a leitura. Tem tetos de páginas e de células, como os outros leitores de PDF.
2. **Os eleitos, pela coluna** (`cne_mapa_al_colunas.py`). Uma célula é da lista cuja sigla começa
   onde ela começa. A ordem de cada eleito é a que tem na coluna. Uma célula recolhida por baixo de
   um nome, ou uma palavra só por baixo dele, é a continuação do nome; uma palavra partida por
   hífen no fim da linha junta-se sem o hífen (78 nomes, contados numa nota da fonte). Uma linha é
   de siglas se for a primeira do bloco, ou se todas as células tiverem forma de sigla e a linha
   estiver no topo de uma página ou a mais de 10,5 pontos da anterior (as linhas de nomes distam
   8,5 a 9). As chamadas `(1)` para as observações do fim do distrito são contadas e não ficam no
   nome; nem as observações nem o anexo das denominações são lidos.
3. **Um bloco que não diz de que lista é cada nome não é carregado.** O leitor dá-o por não lido,
   com o motivo, e não guarda nenhum dos seus nomes:
   - `nomes-juntos`: uma célula que acaba a menos de 2 pontos do início da coluna seguinte (as
     células legítimas acabam pelo menos 5 pontos antes) — são dois nomes seguidos;
   - `siglas`: uma linha de siglas com uma célula que não é sigla, ou com a mesma sigla duas vezes;
   - `fora-de-coluna`: uma célula que não começa onde começa uma coluna nem é continuação;
   - `nome`: uma célula que não tem forma de nome, uma continuação sem nome por cima, um nome que
     acaba em hífen sem continuar;
   - `lista-sem-nomes` e `sem-linhas`: uma sigla sem nomes por baixo, um cabeçalho sem nada.
   Duas salvaguardas olham para o mapa inteiro: uma palavra só, tomada por continuação de um nome,
   não pode ser uma sigla que o mapa usa; e uma sigla sozinha no topo de uma página só encabeça uma
   coluna se for sigla noutro bloco. Nos dois casos o bloco fica por ler.
4. **Uma correção confirma cada bloco por ler** (`blocos_por_ler` em `data/overrides/<ato>.yaml`):
   o órgão, o distrito, o concelho e a freguesia do cabeçalho, o motivo e a evidência (a página).
   A construção falha se o leitor der por não lido um bloco que nenhuma correção nomeia, e se uma
   correção nomear um bloco que o leitor lê. A correção não fornece nenhum valor: só torna visível,
   num ficheiro versionado, o que fica de fora e porquê.
5. **Tudo o resto falha a leitura**, sem citar o texto: um cabeçalho fora da parte dos eleitos, um
   código onde não há cabeçalho, um cabeçalho com células a mais ou a menos, um órgão duas vezes
   no mesmo concelho, uma freguesia duas vezes, uma linha sem bloco, a data do ato que não é a do
   mapa. A mensagem dá a página e a forma da linha, com as letras trocadas por `X`.
6. **Territórios pelo nome, como no ADR 0022; o código impresso só dentro do concelho.** O concelho
   é o que tem esse nome no distrito ou na região do título, ou o que uma correção
   `territorios_de_eleitos` diz. A freguesia é a que tem esse nome no concelho. Onde o nome não é o
   da lista do ato, serve o código impresso no cabeçalho **se for o de uma freguesia desse mesmo
   concelho** (os das ilhas, traduzidos dos distritos de 1970): fica com `metodo = codigo` ou
   `codigo-1970` e `nome_confere` falso, e aparece na verificação `territorio-nome-diferente`. Um
   código de outro concelho não liga nada, e dois cabeçalhos do mesmo órgão no mesmo território
   falham a construção. Um concelho sem bloco municipal é nomeado pelos cabeçalhos das suas
   freguesias.
7. **A sigla é a que o mapa imprime.** A salvaguarda do ADR 0022 que recusa um eleito sob uma sigla
   que nenhuma lista do ato tem não se aplica a este mapa, porque as siglas dos grupos de cidadãos
   só existem nele; substituem-na as salvaguardas do ponto 3. A verificação `candidatos-sem-lista`
   lista essas listas sem resultados sob a mesma sigla.
8. **Nada é derivado desta fonte**, como no ADR 0022: não dá votos lidos, logo não há presidente
   derivado, e os mandatos do escrutínio provisório não fazem de ninguém eleito.

## Consequências

- Autárquicas de 2009: **42 210 eleitos** dos três órgãos (1 991 de câmara em 299 concelhos, 6 094
  de assembleia municipal em 281, 34 125 de assembleia de freguesia em 4 066 freguesias).
- **86 blocos ficam por ler**, cada um com a sua correção: 79 com dois nomes seguidos, 5 com uma
  linha de siglas que não o é, 1 com uma coluna fora do sítio e 1 com um nome por acabar; são 7
  câmaras, 25 assembleias municipais e 54 assembleias de freguesia. Com os dois concelhos sem bloco
  municipal no mapa, faltam os eleitos de 9 câmaras e de 27 assembleias municipais.
- 4 732 cabeçalhos: 4 422 pelo nome da lista, 2 pela parte entre parênteses, 278 pelo código
  impresso dentro do concelho, 26 pelo código de 1970 e 4 por duas correções (dois concelhos, na
  câmara e na assembleia municipal).
- **Controlo com o escrutínio provisório**, que não corrige nenhuma das fontes: o número de eleitos
  de cada órgão é o dos mandatos das folhas do SGMAI nas 299 câmaras, nas 281 assembleias municipais
  e em 4 047 das 4 066 assembleias de freguesia carregadas; por lista, com os grupos de cidadãos
  somados, 4 597 dos 4 646 órgãos coincidem. As diferenças são deslocações de um mandato,
  territórios sem mandatos no provisório e siglas que o próprio mapa imprime de outro modo; ficam
  no aviso `eleitos-candidatos` (82 linhas).
- O relatório de 2009 passa a ter 789 linhas em `candidatos-sem-lista` (as siglas próprias dos
  grupos de cidadãos e as coligações que o provisório escreve de outro modo) e 337 em
  `territorio-nome-diferente`.

## Riscos que ficam

- Uma palavra só por baixo de um nome é tomada por continuação. Se o mapa tivesse uma lista nova,
  de sigla nunca usada noutro bloco, a começar a menos de 10,5 pontos do nome anterior, os seus
  nomes iriam para a lista de cima. Não foi encontrado nenhum caso: as 71 linhas de siglas
  interiores medidas estão todas a 12 pontos ou mais, ou no topo de uma página.
- Dois nomes seguidos em que o primeiro acabe antes da coluna seguinte não se distinguem de um nome
  comprido. O nome mais comprido carregado tem onze palavras.

## O que fica por ler

- Os 86 blocos acima. Separar dois nomes seguidos pediria adivinhar onde acaba um e começa o outro;
  não se faz.
- Os quadros de resultados e de percentagens e mandatos do mapa de 2009: os resultados continuam a
  vir das folhas do SGMAI, provisórios.
- O mapa de 2001, as relações de deputados das regionais e os presidentes de câmara de 1976 a 2005
  continuam como o ADR 0022 os deixou.
