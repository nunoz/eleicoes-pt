# 0016 — Listas e eleitos por ato, órgão e território

Estado: aceite (2026-12-25). Acrescenta ao [ADR 0011](0011-candidaturas-e-pessoas.md), ao
[ADR 0013](0013-sitio-estatico-em-python.md) e ao
[ADR 0015](0015-consulta-com-filtros-no-navegador.md); não substitui nenhum. As condições do
[ADR 0006](0006-dados-pessoais.md) para publicar nomes não mudam.

## Contexto

O sítio só deixava chegar aos nomes das listas por uma pesquisa por nome. Quem consulta um
território quer a pergunta inversa: «quem eram os candidatos desta lista neste círculo?», «quem foi
eleito para esta câmara?». Os dados já lá estão — 179 934 candidaturas em 16 atos, todas num
território que tem resultados — mas não havia vista que os mostrasse por território.

## Decisão

1. **Uma vista «Listas e eleitos» na consulta**, para o ato, o órgão e o território escolhidos:
   os nomes de cada lista, com lugar (efetivo ou suplente), posição, se foi eleito e a fonte. As
   listas aparecem pela ordem dos votos nesse território.
   - Quando as fontes dão nomes num território mais largo (os candidatos à Assembleia da República
     são do círculo, não do concelho), mostram-se os desse território e isso é dito.
   - Quando os dão mais abaixo (as assembleias de freguesia), mostra-se a lista dos territórios que
     têm nomes, com o número de listas, de nomes e de eleitos, para escolher um.
   - Filtros por lista, por quem a fonte dá como eleito e por texto do nome.
2. **A vista vive numa página própria, `listas.html`, com `noindex, nofollow`**, como a página de
   candidatos. Na consulta e nas páginas dos atos o separador «Listas e eleitos» é uma passagem para
   essa página, com o mesmo ato, órgão e território; os outros separadores voltam à consulta. Assim
   nenhum nome é escrito numa página que os motores de busca possam indexar, e a regra não depende
   do `robots.txt`, que numa página de projeto do GitHub não é lido.
3. **Documentos de dados** em `dados/pessoas/listas/<ato>/<órgão>/`, cortados como os resultados
   (um por unidade abaixo de uma raiz, e `topo`): por território, as linhas
   `[lista, efetivo, posição, eleito, fonte, pessoa, nome]`. Um índice por órgão diz que
   territórios têm nomes. `atos.json` passa a dizer, por ato e órgão, em que níveis há nomes — é
   isso que faz aparecer o separador — e fica vazio num sítio construído sem listas.
4. **Nada é fundido nem deduzido.** Onde duas fontes dão o mesmo lugar (o mapa de eleitos da CNE e
   o primeiro nome de cada lista no sítio do SGMAI, nas câmaras de 2017 a 2025), há uma linha por
   fonte, cada uma com a sua, e as contagens dizem-se de linhas, não de pessoas. «Eleito» fica em
   branco onde a fonte não diz, o número de eleitos não aparece onde nenhuma fonte o diz, e uma
   lista sem sigla na fonte fica sem sigla.
5. **Dados pessoais**: os mesmos campos de sempre (ADR 0006). O que se escolhe ou escreve nesta
   vista (lista, só eleitos, texto do nome) fica na memória da página e não vai para o endereço,
   que só leva o ato, o órgão e o território. Não há descarga em CSV dos nomes: o arquivo de
   candidaturas continua a depender da decisão do responsável. As linhas da lista de supressão não
   chegam aqui, pela mesma verificação que já parava o sítio.
6. `eleicoes-pt site --sem-pessoas`, ou um conjunto de dados sem a ligação de pessoas, não escreve
   nenhum destes documentos; a página existe, diz que o sítio foi construído sem listas e não tem
   a consulta, e as páginas dos atos deixam de apontar para ela.

## Consequências

- O sítio cresce cerca de 16 MB (381 documentos).
- Passar da consulta para as listas carrega outra página; os documentos de resultados já estão em
  memória do navegador, por isso a passagem é rápida.
- Os atos sem nomes carregados (os anteriores a 2013, as presidenciais, os referendos, as
  regionais vindas dos mapas e do livro da CNE) não têm o separador; na página de listas só se
  oferecem os atos que têm nomes.

## Alternativas consideradas

- **Separador dentro da própria consulta:** mais direto, mas escreveria nomes numa página
  indexável; pedir a não indexação por script não é garantido.
- **Pôr `noindex` na consulta toda:** tiraria os resultados dos motores de busca para proteger uma
  das quatro vistas.
