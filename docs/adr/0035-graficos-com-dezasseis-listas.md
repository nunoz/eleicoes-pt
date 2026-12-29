# 0035 — Gráficos com dezasseis listas

Estado: aceite (2026-12-29). Altera o ponto 4 do
[ADR 0015](0015-consulta-com-filtros-no-navegador.md): o gráfico mostrava no máximo oito listas. O
[ADR 0036](0036-evolucao-por-ato.md) substitui os pontos 1 a 3.

## Contexto

O gráfico de evolução abria com as seis listas de maior percentagem e aceitava oito, tantas quantas as
cores da paleta. Em muitos territórios ficavam de fora listas que elegeram: nas legislativas, 21 listas
tiveram deputados desde 1976. Para trocar uma lista era preciso encontrá-la entre dezenas de botões.

## Decisão

1. **Dezasseis listas: oito cores em dois estilos.** Da nona em diante a cor repete-se com a linha
   pontilhada e o ponto vazio. As cores continuam a ser as oito verificadas em conjunto. A linha
   tracejada continua reservada à abstenção.
2. **O gráfico abre com as seis listas de maior percentagem e todas as outras com eleitos** em algum dos
   atos mostrados, por ordem da melhor percentagem, até dezasseis. Vale na consulta e na página de
   território. Quando não cabem todas, a página diz quantas ficaram de fora.
3. **Só conta como eleito um mandato que a fonte publica nesse território.** Onde a fonte não dá mandatos
   (as legislativas num concelho, por exemplo), o gráfico abre só com as seis maiores.
4. **Escolha por etiquetas e pesquisa**, na consulta: cada lista do gráfico é uma etiqueta que a retira, um
   campo procura e acrescenta as outras, e há atalhos para as listas com eleitos, para as seis maiores e
   para limpar. Tudo funciona com o teclado e cada mudança é anunciada a leitores de ecrã.

Os mapas ficam com três cores ([ADR 0017](0017-mapas-com-a-caop.md)).

## Alternativas rejeitadas

- **Mais cores:** a paleta só foi verificada para oito, e acima disso as cores deixam de se distinguir,
  sobretudo com daltonismo.
- **Vinte e quatro listas, com um terceiro estilo:** o gráfico fica demasiado denso.
- **Sem limite:** as assembleias de freguesia no país têm 124 listas com eleitos; as combinações de cor e
  estilo repetiam-se e deixavam de identificar a lista.
- **Só as listas com eleitos no último ato:** esconde as que elegeram no passado, que são parte da evolução.
