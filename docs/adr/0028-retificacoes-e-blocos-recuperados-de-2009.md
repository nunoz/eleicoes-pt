# 0028 — Retificação do mapa de 2009 e blocos de eleitos recuperados

Estado: aceite (2026-12-28). Completa o [ADR 0023](0023-eleitos-de-um-mapa-impresso-em-colunas.md) e
o [ADR 0026](0026-resultados-definitivos-dos-mapas-em-pdf.md).

## Contexto

O Mapa Oficial n.º 1-A/2010, das autárquicas de 2009, não traz a câmara nem a assembleia municipal
de Oeiras e de Sintra. A Declaração de Rectificação n.º 13-B/2010 (Diário da República, 1.ª série,
n.º 89, de 7 de maio de 2010) publica-as: resultados, percentagens, mandatos, eleitos e anexo, com os
mesmos quadros.

Dos blocos de eleitos do mapa, 85 ficavam por ler, 79 deles porque o nome de uma lista acaba tão
perto do nome da lista seguinte que os dois saíam juntos.

## Decisão

1. **A retificação é uma fonte própria** (`cne-mapa-retificacao`), definitiva. As linhas do mapa e as
   da retificação nunca se juntam numa só; aqui nem coincidem, porque o mapa omite esses órgãos.
2. **O distrito vem do catálogo.** A declaração não o imprime; é o do código dos concelhos (11,
   Lisboa). Os concelhos ligam-se pelo nome dentro dele, como os do mapa.
3. **Um cabeçalho gralhado.** O bloco da assembleia municipal de Sintra traz também o nome de uma
   freguesia. O código impresso termina em `00` e o órgão é municipal: o nome da freguesia é ignorado.
4. **A declaração tem de ser a deste ato.** A data das eleições é lida no texto que antecede os
   quadros; sem ela, a leitura falha.
5. **Segunda leitura com um intervalo menor.** Os blocos em que há nomes juntos são lidos outra vez com
   um intervalo entre colunas de 0,8 do corpo da letra, em vez de 1,5. Um bloco só fica se **o número
   de nomes de cada lista for o dos mandatos que o quadro II lhe dá**; se não for, continua por ler.
   Os blocos já lidos à primeira não mudam.

## Consequências

- Oeiras e Sintra passam a ter resultados definitivos, 88 eleitos e os dois presidentes de câmara.
- Dos 85 blocos por ler, **78 passam a ler-se** (1 387 eleitos). Ficam sete: cinco com um texto que não
  é sigla na linha das siglas, um com um texto que não é nome e a freguesia de Santa Isabel (Lisboa),
  em que o mapa nomeia seis eleitos de uma lista com sete mandatos.
- O ato fica com 43 692 eleitos. Os avisos descem de 344 para 67.
- Nenhum dos nomes lidos à primeira muda com o intervalo menor, o que se verificou no mapa inteiro.
