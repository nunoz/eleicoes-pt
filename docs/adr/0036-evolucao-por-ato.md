# 0036 — Evolução por ato, em barras

Estado: aceite (2026-12-29). Altera o ponto 4 do
[ADR 0015](0015-consulta-com-filtros-no-navegador.md) e substitui os pontos 1 a 3 do
[ADR 0035](0035-graficos-com-dezasseis-listas.md); a escolha por etiquetas e pesquisa mantém-se.

## Contexto

A evolução de um território abria com um gráfico de linhas quase ilegível. Cada coligação é outra lista
([ADR 0033](0033-siglas-normalizadas.md)), por isso as linhas partem-se: nas legislativas, o PPD/PSD
«cai» para 1,5 % em 2015 e desaparece em 2024, quando concorreu coligado. Identificar uma linha obrigava a
ir e vir à legenda, e as dezasseis listas do ADR 0035 tornaram o gráfico mais denso. Na tabela, o nome
completo do ato ocupava várias linhas em cada célula.

## Decisão

1. **A evolução abre em barras, uma por ato**, do mais recente para o mais antigo, na consulta e na página
   de território. A escala vai sempre de 0 a 100 % dos votantes e as listas estão por ordem de votos, com a
   sigla que a fonte escreve. O que falta até 100 % fica vazio e a página diz o que é. Sem votantes
   publicados não há barra.
2. **As listas abaixo de 4 % aparecem juntas em «outras»**, só para leitura, com quantas são. A soma é das
   listas de um só ato e território e não entra no conjunto de dados.
3. **Destacar uma lista** realça-a em todos os atos. Destacar um partido realça também as coligações em que
   entrou, cada uma com o seu valor: nada é somado nem repartido. Um grupo de cidadãos e uma sigla por
   explicar só são iguais a si próprios, e um partido não se liga ao que o antecedeu.
4. **A cor é um indício, não a chave.** É a cor habitual da lista, diluída, com o nome escrito por cima na cor
   do texto; por isso pode repetir-se numa barra. Uma lista sem cor habitual fica cinzenta, tal como os
   candidatos e as respostas, que são outros em cada ato e não se destacam.
5. **As linhas ficam na vista «Tendência»**, que o endereço guarda (`vis=tendencia`). Abre com as quatro
   listas mais votadas do último ato e mostra no máximo oito, uma por cor da paleta. O segundo estilo de
   linha deixa de existir.
6. **As tabelas de atos mostram a data**; o nome completo fica para leitores de ecrã e ao apontar.

Cada barra é uma só paragem da tecla Tab, com setas para percorrer as listas e Esc para retirar o destaque.

## Alternativas rejeitadas

- **Matriz de listas por atos:** a mais exata, mas repete a tabela e não cabe num telemóvel.
- **Um gráfico pequeno por lista:** mostra bem a tendência, mas deixa cada coligação num painel à parte.
- **Juntar a coligação ao seu maior partido:** daria uma linha contínua, mas atribuía a um partido votos que
  a fonte dá à coligação.
