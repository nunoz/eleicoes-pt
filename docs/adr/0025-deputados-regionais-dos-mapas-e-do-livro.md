# 0025 — Deputados regionais dos mapas oficiais e do livro da CNE

Estado: aceite (2026-12-28). Substitui o ponto 7 do
[ADR 0014](0014-regionais-dos-mapas-e-do-livro-da-cne.md), que deixava os eleitos por ler, e fecha o
ponto «Regionais de 1996 a 2020» do que o [ADR 0022](0022-eleitos-de-um-mapa-que-so-da-nomes.md)
deixou por ler. Não altera o [ADR 0006](0006-dados-pessoais.md) nem o
[ADR 0011](0011-candidaturas-e-pessoas.md).

## Contexto

Os vinte atos regionais que não têm folhas do SGMAI (Açores de 1976 a 2020, Madeira de 1976 a 2004)
estão carregados dos mapas oficiais e do livro da CNE. As mesmas fontes trazem os nomes dos eleitos:

- **os dez mapas de 1996 a 2020** têm, junto do quadro, a relação dos deputados: o círculo, cada
  lista com o número de eleitos entre parênteses e um nome por parágrafo, acabado em ponto final. A
  forma muda de mapa para mapa: círculos com ou sem número, o cabeçalho do Diário da República a meio
  de uma lista, nomes e denominações em duas linhas, um nome sem o ponto final;
- **o livro** (`res_alr.pdf`) tem uma página por ato e região, de 1976 a 1996, com as listas, o número
  de eleitos de cada uma e os nomes, **sem dizer em que círculo foi eleito cada um**.

## Decisão

1. **Os eleitos são lidos das fontes já registadas** (`cne_eleitos_regionais.py`), sem descargas
   novas: dos mapas de 1996 a 2020 e do livro para 1976 a 1992. As páginas de 1996 do livro não são
   carregadas.
2. **O número impresso confere cada lista.** A construção falha se os nomes lidos não forem tantos
   quantos a fonte diz, se os do círculo não somarem o número que o mapa imprime ou se um círculo não
   estiver no quadro de resultados. A mensagem dá o lugar e a forma da linha, nunca o texto.
   O `fonte_local` de cada nome é o do início da sua lista, que pode acabar na página seguinte.
3. **Cada nome fica ligado ao território que a fonte lhe dá**: a ilha, o concelho ou o círculo de
   compensação nos mapas; **a região no livro**. Não se deduz o círculo a partir dos mandatos. O nível
   vem de cada linha (`Eleito.nivel`) e não do órgão, que na Madeira mudou de círculo em 2007.
4. **A ordem é a de impressão dentro da lista**, com uma nota da fonte a dizer que não é
   necessariamente o lugar que a pessoa ocupava na lista de candidatos.
5. **Nada é corrigido.** A sigla fica como está junto dos nomes, mesmo onde o quadro do mesmo mapa a
   escreve de outra forma. Um nome com palavras que o texto extraído cola fica como foi lido, e uma
   nota da fonte diz quantos há.
6. **A verificação `eleitos-mandatos` compara só nos níveis em que a fonte nomeia pessoas.** Com o
   livro, compara a região e não os círculos.
7. **A ligação de pessoas segue as regras do ADR 0011**, sem regra nova: o lugar de um eleito do livro
   é a região, que não é o mesmo lugar que uma ilha ou um concelho dela.

## Consequências

- 1 049 deputados: 616 dos Açores e 433 da Madeira; 477 vêm do livro e 572 dos mapas. Em todas as
  listas há tantos nomes como eleitos impressos, e em cada ato tantos como mandatos da região.
- O livro imprime 44 eleitos no total dos Açores em 1980, mas os números das listas e os nomes somam
  43, que é também o total de mandatos carregado. Fica em nota da fonte.
- Cinco atos ganham avisos `eleitos-mandatos`, todos de listas cuja sigla o mapa escreve de duas
  formas: Açores de 1996 (6), 2000 (4) e 2004 (18), Madeira de 1996 (2) e 2004 (2).
- Um nome do mapa da Madeira de 1996 tem palavras coladas.
- Uma pessoa eleita em 1992 e em 1996 fica em dois registos, a não ser que uma revisão manual os una.
- O sítio mostra os eleitos do livro na página da região e os dos mapas na de cada círculo.

## Alternativas consideradas

- **Deduzir o círculo dos eleitos do livro** pelos mandatos de cada lista em cada ilha: só seria certo
  para listas que elegeram num só círculo, e era um valor que a fonte não publica.
- **Igualar as siglas do quadro e da relação:** tirava os avisos, mas escrevia uma sigla que não é a
  impressa num dos dois lugares.
- **Separar as palavras coladas** por uma regra de maiúsculas: a regra não sabe onde acaba «e».
