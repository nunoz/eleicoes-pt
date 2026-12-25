# 0014 — Regionais de 1976 a 2020: mapas oficiais e livro da CNE

Estado: aceite (2026-12-25). Acrescenta ao [ADR 0004](0004-fontes-e-proveniencia.md), ao
[ADR 0007](0007-territorio-e-validacao.md), ao [ADR 0010](0010-definitivo-por-circulo.md) e ao
[ADR 0012](0012-paginas-pdf-e-referendos.md); não substitui nenhum.

## Contexto

O SGMAI só publica folhas das eleições regionais da Madeira desde 2007 e dos Açores desde 2024.
Para os vinte atos anteriores (Açores de 1976 a 2020, Madeira de 1976 a 2004) a CNE tem:

- o **mapa oficial** de cada ato, cópia do Diário da República. De 1996 em diante é um PDF com
  texto, impresso de lado, com uma linha por círculo; de 1976 a 1992 é uma digitalização só em
  imagem;
- um **livro** (`res_alr.pdf`, 75 páginas, com texto) com os resultados dos seis atos de 1976 a
  1996 de cada região, por círculo, uma coluna por ato.

Na Madeira, até 2004, cada concelho era um círculo eleitoral; nos Açores o círculo é a ilha e,
desde 2008, há um círculo regional de compensação.

## Decisão

1. **De 1996 a 2020 o ato é lido do mapa oficial** (`cne-mapa-regional`, oficial, definitivo):
   total da região, uma linha por círculo (ilha ou concelho) e, onde existe, o círculo de
   compensação, que tem mandatos e não tem votos. Não há apuramento provisório nestes atos.
2. **De 1976 a 1992 o ato é lido do livro** (`cne-livro-regional`, oficial, definitivo). O mapa
   digitalizado fica registado como fonte do ato sem linhas (`cne-mapa-regional-imagem`, aviso
   `fonte-por-ler`); não se faz reconhecimento de texto. A coluna de 1996 do livro não é carregada:
   serve de controlo, e é igual aos mapas de 1996 em todas as células lidas das duas regiões.
3. **O livro é lido como está impresso, com o que lhe falta dito em nota da fonte:**
   - só dá as listas que elegeram em algum ato e círculo; os votos das outras não constam e a soma
     dos votos fica abaixo dos votantes (aviso `soma-votos`, esperado);
   - usa uma sigla por força política para os seis atos, que pode não ser a do ato;
   - em 1976 dá brancos e nulos juntos: a linha fica sem brancos e sem nulos e o valor conjunto vai
     para nota, como no [ADR 0010](0010-definitivo-por-circulo.md);
   - não imprime o total de mandatos de cada círculo: fica vazio;
   - uma linha de mandatos com menos células do que atos não diz a que ato pertence cada uma: os
     mandatos dessa lista nesse círculo ficam vazios, com nota;
   - as páginas dos concelhos da Madeira têm «AÇORES» no cabeçalho: pertencem à Madeira pela ordem
     do livro, e o facto fica em nota.
4. **Uma linha do mapa que o texto extraído deixa ler de mais de uma maneira** (células partidas
   ou coladas pela extração) só é aceite se exatamente uma leitura tiver mandatos que somam ao
   total impresso na própria linha; caso contrário a construção falha. É uma verificação da
   leitura: nenhum valor é calculado. Onde o mapa deixa em branco os mandatos de uma lista que não
   elegeu, lê-se zero e a nota da fonte di-lo.
5. **O nível em que se elege passa a ser do ato**, não só do órgão: `Ato.elege`. Na Madeira até
   2004 os mandatos são conferidos com o método de Hondt por concelho; desde 2007, pela região.
6. **Território** ([ADR 0008](0008-territorio-ao-longo-do-tempo.md)): as ilhas ligam-se pelo nome,
   com ou sem a palavra «Ilha», dentro da região; os concelhos pelo nome dentro da região; o
   círculo de compensação é definido pela fonte (`CN-CCOMPENSACAO`). Um nome que sirva a duas
   ilhas, ou a nenhuma, falha a construção.
7. **Os nomes dos deputados eleitos**, que o livro e os mapas listam, não são lidos nesta fase:
   ficam como lacuna em `coverage.md`.

## Consequências

- O conjunto passa a ter os 86 atos gerais. Os vinte novos param no círculo: não há fonte oficial
  por freguesia.
- Os dez atos de 1976 a 1992 são parciais por construção (listas sem mandatos em falta) e
  dependem de uma publicação secundária da CNE; quando os mapas digitalizados forem lidos, passam
  a ser a fonte e o livro fica como segunda leitura.
- As incoerências da própria fonte ficam listadas nos relatórios, sem correção: totais do livro
  que diferem da soma dos círculos, dois mandatos de 1976 na Madeira que diferem do método de
  Hondt, um voto a mais numa linha do mapa dos Açores de 2008 e uma lista com valor diferente numa
  linha do mapa da Madeira de 2000.
- A leitura do livro faz-se pelos operadores de desenho do PDF, porque as colunas estreitas são
  desenhadas carácter a carácter; páginas e operadores têm limite, como as outras fontes
  ([ADR 0012](0012-paginas-pdf-e-referendos.md)).
