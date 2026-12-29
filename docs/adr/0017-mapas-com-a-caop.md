# 0017 — Mapas com os limites da CAOP

Estado: aceite (2026-12-25). Acrescenta ao [ADR 0013](0013-sitio-estatico-em-python.md) e ao
[ADR 0015](0015-consulta-com-filtros-no-navegador.md), que deixaram os mapas como lacuna; aplica a
licença fixada no [ADR 0003](0003-licencas.md) e a regra das fontes do
[ADR 0004](0004-fontes-e-proveniencia.md). Não substitui nenhum.

## Contexto

A consulta mostra tabelas e gráficos, mas não deixa ver um resultado no território. Um mapa pede
limites administrativos, que nenhuma fonte eleitoral traz. A fonte oficial é a Carta Administrativa
Oficial de Portugal (CAOP), da Direção-Geral do Território (DGT), publicada sob CC BY 4.0 em
GeoPackage, um ou dois ficheiros por parte do país (continente, Açores em dois grupos, Madeira),
cada parte no seu sistema de coordenadas.

Três factos condicionam o desenho:

- os códigos mudam de mãos: as freguesias foram renumeradas em 2013 e em 2025, e três concelhos
  nasceram em 1998. Um código de um ato não é, por si, o mesmo lugar numa edição da CAOP;
- o sítio não tem etapa de construção nem bibliotecas no navegador, e a sua política de segurança
  de conteúdos não admite recursos de terceiros;
- num mapa quaisquer dois territórios podem ser vizinhos, o que aperta a escolha das cores.

## Decisão

**Fonte.** As edições de 2024 e de 2025 da CAOP, descarregadas dos servidores da DGT
(`www.dgterritorio.gov.pt` e `geo2.dgterritorio.gov.pt`) pelo cliente do projeto, com entrada no
manifesto. São 284 MB em seis arquivos; não são redistribuídos. O serviço `ogcapi.dgterritorio.gov.pt`
não é usado: o seu `robots.txt` exclui tudo. A edição de 2024 tem as freguesias em vigor de 2013 a
2025; a de 2025, as criadas pela desagregação de 2025.

**O que o projeto faz à fonte** (`eleicoes-pt geo`, módulo `geografia.py`), e nada mais:

1. lê as três camadas (distritos ou ilhas, municípios, freguesias) e guarda código, nome e forma. Um
   ficheiro sem as camadas, colunas, sistema de coordenadas ou edição esperados pára a leitura;
2. simplifica cada camada inteira de uma vez (tolerância de 300 m, 150 m e 50 m), de modo que dois
   vizinhos continuam a partilhar a mesma fronteira, sem falhas nem sobreposições;
3. deixa de fora as partes de um território a mais de 50 km da sua parte principal (as Selvagens),
   que encolheriam todos os mapas que o mostram; a página de fontes do sítio di-lo;
4. põe as ilhas numa coluna ao lado do continente, à mesma escala, fora da sua posição geográfica;
5. junta as ilhas de cada arquipélago na região autónoma, que a CAOP não desenha. A região leva o
   identificador do projeto (`PT-20`, `PT-30`) e nenhum nome da fonte.

Os anéis de cada forma são orientados de modo que um enclave fique vazio e seja desenhado pelo
território a que pertence. O resultado fica em `data/processed/_geografia/<edição>/`, fora do Git, como texto de caminhos SVG
em metros inteiros: cerca de 3,6 MB por edição.

**Quando um ato é desenhado.** Dentro de um distrito ou de uma ilha, e para cada nível, o ato só é
desenhado com uma edição quando os dois têm exatamente os mesmos códigos com os mesmos nomes
(comparados sem acentos nem maiúsculas). Falta um território, sobra um ou muda um nome: o grupo
inteiro fica sem mapa nesse nível. Tenta-se primeiro a edição que não é mais antiga do que o ato e
depois a anterior. Um nome que as duas fontes escrevem de forma diferente só é aceite se constar de
`data/overrides/limites.yaml`, com motivo e evidência; são três, todos nos Açores. A lista não
fornece nomes nem códigos, e uma entrada que nenhuma edição confirme falha a construção.

Consequências desta regra, medidas em [quality/mapas.md](../quality/mapas.md): 84 dos 86 atos têm
mapa em algum nível (os outros dois só têm uma linha nacional). Os distritos do continente
desenham-se em todos; as ilhas da Madeira, em todos os que as têm; as dos Açores, de 1992 em diante
(antes não coincidem com a edição).
Os concelhos desenham-se inteiros desde 1999; de 1993 a 1997 faltam os de três distritos, onde
nasceram concelhos em 1998, e antes de 1993 faltam mais. As freguesias desenham-se inteiras de 2013
em diante; até 2011 só em parte, nos distritos e ilhas onde o conjunto não mudou.

**Os limites são os da edição, não os da data do ato.** A regra garante que o conjunto de
territórios é o mesmo; não garante que nenhuma fronteira foi acertada entretanto. Cada mapa diz a
edição que usa e que os limites podem diferir dos da data do ato.

**No sítio.** Um separador «Mapa» na consulta, desenhado em SVG por um módulo próprio
(`assets/mapa.js`), sem biblioteca. Mostra os territórios logo abaixo do escolhido, com o nome do seu
nível («Concelhos», «Regiões autónomas e distritos»), ou outro nível inteiro que tenha resultados,
pintados pela lista mais votada, pela percentagem de uma lista ou pela abstenção. Passar o cursor
lê um território; clicar abre-o. Com o teclado, as setas percorrem os territórios e Enter abre. Com
o dedo, o primeiro toque lê e o segundo abre. Todos os valores estão também na vista «Territórios».
Cada ato tem um guia (`dados/atos/<ato>/mapa.json`) que diz a edição de cada grupo; as formas vêm de
`dados/geo/<edição>/`, carregadas só quando o separador é aberto. Um sítio construído sem limites
não oferece o separador.

**Cores.** As oito cores dos gráficos não passam a verificação de vizinhança em conjunto: nenhum
subconjunto de quatro passa nos fundos claro e escuro. Por isso o mapa da lista mais votada dá cor
só às três listas que ganham mais territórios, numa das dez combinações de três que passam, e
procura manter a cor habitual de cada lista; as restantes ficam a cinzento, com o nome na leitura e
na tabela. As percentagens usam cinco classes de largura igual num só tom, validadas como escala
ordenada em cada fundo.

**Atribuição.** Em cada mapa e na página de fontes: «Limites administrativos: CAOP (edição),
Direção-Geral do Território, CC BY 4.0; geometria simplificada por este projeto».

**Ficheiros não confiáveis.** Um GeoPackage é uma base de dados SQLite. Só são lidas camadas que o
ficheiro guarda como tabelas (uma vista com o nome de uma camada podia correr qualquer consulta),
com limite ao tamanho de cada valor e ao trabalho total da leitura; os nomes de tabelas e colunas
nas consultas são constantes do código.

## Alternativas rejeitadas

- **Desenhar por código apenas.** Pintaria uma freguesia de 2011 com a forma de outra de 2013 com
  o mesmo número.
- **Repositórios comunitários de GeoJSON.** Há fonte oficial; a regra do ADR 0004 não os admite.
- **Uma biblioteca de mapas ou mosaicos de um servidor.** Trazem dependências, recursos de
  terceiros e pedidos a outros servidores, contra o ADR 0013.
- **Simplificar com uma ferramenta de Node.** Acrescentaria uma cadeia de construção. O `shapely`
  (BSD) faz a simplificação que preserva fronteiras partilhadas e é a única dependência nova.
- **Ilhas em caixas com outra escala.** Mais legível ao nível nacional, mas diz áreas falsas; ao
  descer a uma região o mapa já a mostra ao tamanho do ecrã.
- **Cor para todas as listas vencedoras.** Não há quatro cores que se distingam em qualquer
  vizinhança para quem tem daltonismo.

## Lacunas que ficam

- Edições anteriores a 2024: a maior parte das freguesias de antes de 2013 e os concelhos de antes
  de 1998 nos distritos alterados não têm mapa. A CAOP 2012.1 existe em *shapefile* só para o
  continente e não foi carregada.
- Círculos do estrangeiro e consulados não têm limites.
- A simplificação não foi medida contra a área oficial de cada território.
