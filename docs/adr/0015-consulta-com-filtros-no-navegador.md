# 0015 — Consulta com filtros, indicadores e gráficos no navegador

Estado: aceite (2026-12-25). Acrescenta ao [ADR 0013](0013-sitio-estatico-em-python.md); não o
substitui: o sítio continua a ser ficheiros estáticos escritos pelo pacote, sem servidor, sem
bibliotecas e sem pedidos a terceiros. O [ADR 0024](0024-organizacao-pesquisa-e-tema-do-sitio.md)
altera o ponto 8: o tema escolhido passa a ficar guardado no navegador. O
[ADR 0035](0035-graficos-com-dezasseis-listas.md) altera o ponto 4: o gráfico mostra até dezasseis listas.

## Contexto

A primeira versão do sítio (ADR 0013) mostrava um ato de cada vez e deixava percorrer os
territórios de cima para baixo. Não tinha filtros, as tabelas não se ordenavam, não havia gráficos
e as três pesquisas (territórios, partidos, candidatos) só aceitavam texto. Para quem quer responder
a uma pergunta («onde é que esta lista teve mais votos neste distrito?», «como evoluiu este
concelho?») era pouco.

A referência de utilização é uma página de resultados eleitorais com filtros no endereço,
indicadores, e separadores de resultados, mapa e evolução, servida por uma aplicação com servidor e
uma biblioteca de gráficos. O GitHub Pages só serve ficheiros. Mas nada do que essa página faz
precisa de um servidor para este volume de dados: os documentos JSON que o sítio já escreve (um por
ato, órgão e distrito, e um histórico por território até ao concelho) têm tudo, e cada órgão de um
ato cabe em cerca de 1 MB.

## Decisão

1. **Uma consulta única**, em `consulta.html` e também dentro da página de cada ato (aí com o ato
   fixo), feita por módulos ES sem dependências (`sitio/assets/`):
   - **filtros numa só linha**: eleição, ato, órgão e o território em cascata (âmbito, distrito ou
     região, concelho, freguesia — os níveis que o ato tiver). Mudar de ato mantém o território
     quando ele existe no outro ato; quando não existe, a página di-lo e mostra o resultado mais
     abrangente;
   - **indicadores** do território escolhido: inscritos, votantes, abstenção, brancos, nulos e
     mandatos;
   - **três vistas**: *Resultados* (votos por lista, com barra), *Territórios* (os territórios
     abaixo do escolhido, ou todos os de um nível — por exemplo os 308 concelhos ou as freguesias de
     um distrito —, com filtro por nome, por lista mais votada e por lista escolhida) e *Evolução*
     (gráfico de linhas e tabela do mesmo território em todos os atos do mesmo órgão);
   - **tudo o que se escolhe fica no endereço** (`?ato=…&org=…&u=…&t=…&sep=…&niv=…&lista=…`), para
     partilhar e para o botão de retroceder funcionar.
2. **Tabelas ordenáveis** em todo o sítio (clique no cabeçalho, com `aria-sort`), mostradas em
   partes de cem linhas, e **descarga em CSV** do que a tabela mostra, feita no navegador. Cada
   linha do CSV leva o identificador da fonte. O texto que uma folha de cálculo leria como fórmula é
   neutralizado.
3. **Filtros nas pesquisas**: territórios por nível e por distrito, região ou círculo; partidos e
   listas por eleição e por terem tido mandatos, com a melhor percentagem e um gráfico por sigla;
   candidatos por eleição e por terem sido eleitos.
4. **Gráficos em SVG escritos à mão**, sem biblioteca:
   - a forma segue o que os dados fazem: barra junto de cada linha de uma tabela para a grandeza,
     linhas para a evolução. Um só eixo, sempre a partir de zero;
   - **paleta de oito cores verificada como conjunto** para o fundo claro e para o escuro (faixa de
     luminosidade, croma, separação para daltonismo entre cores vizinhas, contraste). Uma série
     mantém a cor enquanto está no gráfico; uma lista conhecida fica com a cor habitual quando está
     livre; não há nona cor: o gráfico mostra no máximo oito listas;
   - a cor nunca é o único sinal: há legenda, leitura de todos os valores ao passar o ponteiro ou
     com as setas do teclado, e a tabela ao lado tem os mesmos números. O texto nunca usa a cor da
     série.
5. **O que é calculado diz-se calculado.** Percentagens e abstenção (inscritos menos votantes) são
   feitas no navegador a partir dos números de uma linha, só para leitura, e nunca entram no
   conjunto de dados nem no CSV. A abstenção só aparece quando os dois números existem e são
   coerentes. As séries da evolução usam a sigla tal como cada fonte a escreve: uma coligação ou uma
   mudança de nome é outra série (ADR 0007), e isso está escrito junto do gráfico.
6. **Fontes discriminadas** como antes: a vista de resultados nomeia a fonte da linha; a lista de
   territórios nomeia as fontes das suas linhas e ganha uma coluna «Fonte» quando há mais do que
   uma; a tabela da evolução tem a fonte de cada ato.
7. **Dados pessoais** (ADR 0006, ADR 0011): nada muda no que é publicado. O índice de candidatos
   passa a trazer, por pessoa, os tipos de eleição em que foi candidata e se foi eleita em alguma —
   o que os ficheiros de candidaturas já dizem —, para filtrar sem os carregar. «Eleita» fica por
   dizer quando alguma fonte das suas candidaturas não diz quem foi eleito: nunca se escreve «não»
   por omissão. O que se escreve na pesquisa de candidatos continua a não ir para o endereço, e o
   mesmo vale para o candidato presidencial escolhido na lista de territórios, que fica só na
   memória da página.
8. **Segurança**: a política de conteúdo não muda (`default-src 'none'`, só a própria origem, sem
   `unsafe-inline`). O script continua a escrever só texto (`textContent`), valida os nomes de
   ficheiros que pede e não guarda nada no navegador. Uma falha de leitura mostra só o código do
   erro, nunca o caminho pedido nem um pedaço do ficheiro lido. A largura das barras é posta por propriedade
   do elemento, não por atributo `style`.
9. **Testes**: a lógica sem página (`logica.js`: ordenação, filtros, séries, cores, CSV) tem testes
   em `tests/js/`, corridos pelo `pytest` com o executor de testes do próprio Node quando este
   existe. Não há dependências de Node nem `package.json`.

## Consequências

- O sítio passa a precisar de JavaScript para a consulta; as páginas dos atos continuam a ter o
  resultado mais abrangente de cada órgão em HTML simples, com a fonte.
- A página antiga de percurso por território dentro de cada ato desaparece; os endereços com
  `#t=órgão/unidade/território` deixam de existir. O sítio nunca foi publicado, por isso não há
  ligações a preservar.
- Escolher um nível inteiro a partir do topo (todas as freguesias do país numas autárquicas)
  carrega todos os documentos desse órgão: cerca de 1 MB, em vinte pedidos.
- **Mapas continuam a ser uma lacuna.** Pedem uma fonte nova (a CAOP da DGT), a simplificação das
  geometrias e uma decisão sobre que limites usar em atos anteriores às reorganizações de
  freguesias; ficam para um lote próprio.
- A evolução só existe do concelho para cima, como o histórico: abaixo disso os códigos mudam e a
  tabela de correspondência não foi construída.

## Alternativas consideradas

- **Portar a aplicação de referência (React, encaminhador, biblioteca de gráficos):** daria o mesmo
  aspeto, mas traz a cadeia de ferramentas que o ADR 0013 afastou e centenas de KB de script para
  quatro vistas.
- **DuckDB-WASM sobre os Parquet:** consultas livres, mas dezenas de MB antes da primeira resposta;
  continua a ser o que os ficheiros da versão publicada permitem fazer fora do sítio.
- **Uma biblioteca de gráficos pequena:** evitaria escrever o SVG, mas seria a primeira dependência
  do sítio, a auditar e a servir da própria origem, para dois tipos de gráfico.
