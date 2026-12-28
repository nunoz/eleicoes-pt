# 0022 — Eleitos de um mapa que só dá nomes de territórios

Estado: aceite (2026-12-26). Acrescenta um modo de ligar linhas a territórios aos do
[ADR 0007](0007-territorio-e-validacao.md) e do [ADR 0008](0008-territorio-ao-longo-do-tempo.md), e
um terceiro tipo de correção manual aos do ADR 0007. Não altera o
[ADR 0011](0011-candidaturas-e-pessoas.md) nem o [ADR 0021](0021-presidentes-como-campo-derivado.md).
O [ADR 0026](0026-resultados-definitivos-dos-mapas-em-pdf.md) passou a ler os quadros de resultados
deste mapa: revê os pontos 1 e 7 da decisão.

## Contexto

O mapa oficial das autárquicas de 9 de outubro de 2005 (Mapa Oficial n.º 1-A/2006, Diário da
República, I série-B, n.º 26, suplemento, de 6 de fevereiro de 2006) está no sítio da CNE como um
único PDF com texto, de 732 páginas. Para cada distrito traz os quadros de resultados de cada
concelho, três lado a lado, e depois a relação dos eleitos: sob `CONCELHO:`, a assembleia municipal,
a câmara municipal e cada assembleia de freguesia, com um nome e a sigla da lista em cada linha.

Duas coisas distinguem-no das fontes já carregadas:

- **não tem códigos**: os territórios são só nomes, e os nomes nem sempre são os da lista do INE
  («Feira», «Soza», «Matriz», «N. Sra da Conceição»);
- **os resultados não se leem com segurança**: os quadros estão desenhados lado a lado e o texto
  corrido mistura as colunas. Os resultados de 2005 continuam a vir das folhas do SGMAI.

## Decisão

1. **Só os eleitos são lidos** (`cne_mapa_al_eleitos.py`). A fonte `cne-mapa-eleitos` é definitiva e
   não tem linhas de resultados; a verificação `so-provisorio` passa a olhar para as fontes
   definitivas **com resultados**, para que o ato continue assinalado como só tendo apuramento
   provisório.
2. **O leitor diz o que o mapa diz.** Cada linha é um nome e a sigla com que acaba, tal como
   impressa (o mapa escreve duas vezes «PPD/PSd»); a ordem de cada eleito é a que tem entre os da
   sua lista, pela ordem de impressão, que é a da atribuição dos mandatos. Uma sigla cortada no fim
   da linha é junta à continuação. Falha, sem citar a linha, em tudo o que não reconhece: uma
   mensagem de erro dá a página e a forma da linha (letras trocadas por `X` e `x`), nunca o texto.
3. **O que o mapa imprime além do nome não é carregado**: as denominações das coligações e dos
   grupos de cidadãos que fecham um bloco e a marca `(IND)` dos independentes em listas de
   partidos (457 eleitos). A marca não é um dos campos do [ADR 0006](0006-dados-pessoais.md).
4. **Territórios pelo nome, dentro do que está acima.** A tabela `territorio_alias` regista cada
   cabeçalho com `metodo = so-nome` e, em `codigo_fonte`, a posição do cabeçalho no ficheiro
   (`001`, `001-0001`), que não é um código do território:
   - um concelho é o que tem esse nome na lista do ato e está no distrito ou na região do
     cabeçalho («Açores - Grupo Central» é a região);
   - uma freguesia é a que tem esse nome no concelho; onde não há, a única do concelho cujo nome
     na lista tem o do mapa entre parênteses («Sé» para «Braga (Sé)»), com `nome_confere` falso.
   Nunca se procura um nome fora do concelho, nem se aceita uma semelhança.
5. **Correções versionadas para o resto** (`territorios_de_eleitos` em
   `data/overrides/<ato>.yaml`): o nível, o que está acima e o nome impresso, o nome do território
   na lista do ato, o motivo e a evidência. Ficam com `metodo = correcao`. Uma correção de que o
   cabeçalho não precisa, ou de um cabeçalho que a fonte não tem, falha a construção. Com o campo
   `territorio` vazio, o bloco de uma freguesia **não é carregado** e a nota `blocos por ligar` da
   fonte diz quantos nomes ficam de fora e porquê.
6. **Salvaguardas da construção.** Falha se dois cabeçalhos do mesmo órgão ficarem no mesmo
   território, se um bloco posto de parte tiver um nome que a lista do ato resolve, se um nome
   ficar com parênteses (a marca de independente noutra grafia) e se um eleito vier sob uma sigla
   que nenhuma lista do ato tem — o que apanha uma linha cortada antes da sigla, sem citar a
   palavra.
7. **Nada é derivado desta fonte.** Não dá votos, logo não há presidente derivado (ADR 0021); e os
   mandatos do escrutínio provisório não fazem de ninguém eleito (ADR 0011).

## Consequências

- Autárquicas de 2005: **43 302 eleitos** dos três órgãos (2 046 de câmara, 6 885 de assembleia
  municipal, 34 371 de assembleia de freguesia em 4 135 freguesias); 124 freguesias têm plenário de
  cidadãos, sem eleitos.
- 4 875 cabeçalhos: 4 705 pelo nome da lista, 128 pela parte entre parênteses, 42 por 38 correções
  (4 concelhos, 34 freguesias). A evidência de cada correção é a mesma: é o único território sem
  bloco no concelho (ou no distrito), e os mandatos por lista do escrutínio provisório são os dos
  eleitos do bloco. Um bloco, «Bretanha» em Ponta Delgada, fica por ligar (7 nomes): a lista do ato
  tem «Ajuda da Bretanha» e «Pilar da Bretanha», cada uma com o seu bloco.
- **O mapa e o escrutínio provisório não coincidem em tudo**: em 136 órgãos os eleitos por lista
  não são os mandatos das folhas do SGMAI (aviso `eleitos-candidatos`, 193 linhas), 34 deles em
  Fafe, onde o mapa só imprime um nome por assembleia de freguesia. Fica a diferença registada;
  nenhuma das fontes é corrigida pela outra.
- A verificação `territorio-so-nome` lista os cabeçalhos ligados por um nome que não é o da lista.

## O que fica por ler

- **Autárquicas de 2001** (Mapa Oficial n.º 1-B/2002, 722 páginas): a biblioteca devolve o texto em
  códigos de glifo e cada linha cola o nome a uma guia que o separa da sigla, na mesma fonte
  tipográfica; um nome acabado na letra da guia não se distingue dela. Sem leitura segura dos
  nomes, não se carrega.
- **Autárquicas de 2009** (Mapa Oficial n.º 1-A/2010, 1 064 páginas): tem códigos, mas os eleitos
  das várias listas de um órgão estão em colunas lado a lado e o texto corrido junta-os na mesma
  linha, sem separador. Pede um leitor por posição na página.
- **Regionais de 1996 a 2020**: os dez mapas têm a relação dos deputados em seis formatos, com
  nomes partidos por duas linhas sem marca; e o livro da CNE dá os eleitos de 1976 a 1996 por
  região. Ficam para um lote próprio.
- **Presidentes de câmara de 1976 a 2005** (`ce_al{ano}.pdf`): dão um cargo, que o modelo só tem
  como campo derivado (ADR 0021); carregá-los pede uma decisão própria.
