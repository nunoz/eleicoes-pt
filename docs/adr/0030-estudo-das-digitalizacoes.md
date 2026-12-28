# 0030 — Estudo das digitalizações: o que o reconhecimento de texto consegue ler

Estado: aceite (2026-12-28). É um estudo: não carrega dados, não altera o leitor de nenhuma fonte e não
acrescenta dependências ao projeto.

## Contexto

Os mapas oficiais mais antigos são imagens do Diário da República. Ficam em causa os deputados à
Assembleia da República de 1976 a 1995, os totais das presidenciais de 1976 a 1991, o círculo de cada
eleito regional de 1976 a 1992, os mapas das autárquicas de 1989 a 1997 e o mapa da Constituinte de
1975. O das autárquicas de 2001 tem as letras desenhadas, sem texto que se possa copiar.

## Como se mediu

173 páginas, a 300 pontos por polegada, lidas por dois programas independentes: o Tesseract 5, com o
modelo português, e o reconhecimento de texto do macOS (Vision), este também com a página partida em
dezasseis pedaços ampliados. A leitura foi comparada com valores que já estão carregados de outro
ficheiro: o quadro da CNE para as legislativas, o livro da CNE para as regionais e a relação de deputados
para as europeias. Onde não há outro ficheiro, só se mede em quanto os dois programas concordam. Um valor
conta como lido se aparece na página; não se mediu se foi atribuído ao território e à lista certos, o
que só pode piorar o resultado.

## Resultados

**Nomes**, comparados com outro ficheiro que também os dá:

| mapa | nomes | Tesseract, iguais | Vision, iguais |
|---|---|---|---|
| Europeias 1987, 1989, 1994 | 73 | 79 %, 96 %, 96 % | 83 %, 92 %, 88 % |
| Açores 1980, 1984, 1988 | 138 | 98 %, 89 %, 90 % | 95 %, 89 %, 94 % |
| Madeira 1980, 1984, 1988 | 147 | 89 %, 78 %, 91 % | 89 %, 78 %, 91 % |
| Regionais 1976 (as duas) | 84 | 88 % | 93 % |
| Regionais 1992 (as duas) | 108 | 96 % | 96 % |

Boa parte da diferença não é erro de leitura: o livro e o mapa escrevem alguns nomes de outra maneira. Na
Madeira de 1984, o caso pior, foram vistas na imagem nove linhas em dúvida. Numa, os dois programas leram
a mesma letra errada; nas outras, a leitura é o que o mapa imprime.

**Deputados à Assembleia da República**, sem outro ficheiro com que comparar: os dois programas leem o
mesmo nome em 1 891 linhas, para 1 973 lugares (cerca de 96 %; em cada ato entre 93 % e 98 %).

**Números** (legislativas, valores a partir de 1 000, comparados com o quadro da CNE):

| ato | valores | melhor leitura | lidos igual pelos dois | desses, certos |
|---|---|---|---|---|
| 1976 | 252 | 64 % | 139 | 111 |
| 1979 | 258 | 90 % | 220 | 206 |
| 1980 | 250 | 77 % | 144 | 123 |
| 1983 | 239 | 24 % | 27 | 10 |
| 1985 | 266 | 28 % | 16 | 0 |
| 1987 | 274 | 85 % | 214 | 189 |
| 1991 | 254 | 98 % | 193 | 174 |
| 1995 | 220 | 82 % | 168 | 129 |

Alguns dos valores «errados» são outros números da página, ou diferenças entre o mapa e o quadro. Mesmo
assim, a concordância entre programas, que chega para os nomes, não chega para os números.

**Sem termo de comparação**, linhas de nomes que os dois leem iguais, sobre as que o melhor lê: 1975,
40 em 355; 1993, 144 em 1 034; 1997, 366 em 1 072; 2001, 352 em 409. Em 1989 os números de uma tabela
deitada e miúda só coincidem em 98 de 346.

## Decisão

1. **Nenhum valor lido por reconhecimento de texto entra nos dados** por este estudo. Uma leitura
   automática, mesmo com 99 % de acerto, põe nomes errados numa base que promete dizer o que a fonte diz.
2. **Vale a pena, numa fase própria, os deputados de 1976 a 1995 e o círculo dos eleitos regionais até
   1992.** O mapa imprime quantos elegeu cada lista, o que apanha uma linha perdida; e os dois programas
   concordam em quase todas. A transcrição teria de ser revista por uma pessoa contra a imagem, com prioridade
   para as linhas em que discordam, e ficar guardada como fonte própria, marcada como transcrição. Isso
   precisa de outro ADR e da decisão do responsável do projeto: hoje uma correção manual nunca dá um valor.
   Decidido e feito para os deputados no [ADR 0032](0032-deputados-transcritos-dos-mapas.md).
3. **Os totais das presidenciais de 1976 a 1991 fazem-se à mão.** São cinco voltas com uma tabela cada, em que
   a soma dos votos confere a transcrição. Não precisam de programa nenhum; precisam da mesma decisão.
   Decidido e feito no [ADR 0031](0031-totais-transcritos-das-presidenciais.md).
4. **Não vale a pena o resto.** Os resultados das legislativas já vêm do quadro da CNE. Os mapas das
   autárquicas de 1989 a 1997 e o de 1975 leem-se mal demais, e são milhares de linhas para rever.
5. **O mapa de 2001 fica para uma tentativa à parte.** Não é uma digitalização: as mesmas letras têm sempre
   o mesmo desenho, e ligar cada desenho à sua letra dá uma leitura exata, sem reconhecimento de texto.

## Consequências

- As lacunas de `coverage.md` mantêm-se e passam a dizer o que se mediu.
- Os programas correram fora do projeto. Este documento só tem contagens; as leituras não foram guardadas.
