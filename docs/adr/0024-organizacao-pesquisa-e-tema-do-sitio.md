# 0024 — Organização do sítio, pesquisa global e tema

Estado: aceite (2026-12-28). Acrescenta ao [ADR 0013](0013-sitio-estatico-em-python.md) e ao
[ADR 0015](0015-consulta-com-filtros-no-navegador.md) e altera o ponto 8 deste último: o sítio passa
a guardar uma coisa no navegador, o tema escolhido.

## Contexto

O sítio tinha tudo o que o conjunto de dados diz, mas mal arrumado: nove entradas de menu com o mesmo
peso, uma página inicial feita de 86 datas, páginas de ato com três tabelas quase iguais antes da
consulta, documentos longos sem índice e nenhuma pesquisa que servisse o sítio todo. O responsável
pediu um sítio com a organização e o cuidado visual do sítio do projeto Quayside, e escolheu: refazer
o aspeto e a organização, começar pela pesquisa, manter o verde e ter um botão de tema.

## Decisão

1. **Menu de cinco entradas** (Eleições, Territórios, Partidos, Candidatos, Dados) e um botão para a
   consulta. «Dados» junta as páginas sobre o conjunto: sobre, fontes, cobertura, qualidade e
   privacidade, com menu próprio e o índice dos títulos de cada documento. Em ecrã estreito o menu usa
   o atributo `popover` e funciona sem script.
2. **Página inicial com a pesquisa primeiro**, atalhos e um cartão por tipo de eleição. A lista dos
   atos passa para `atos.html`, por ano, inteira em HTML; o script só acrescenta o filtro por tipo.
3. **Páginas dos atos** com o resultado mais abrangente aberto e os outros do mesmo órgão fechados em
   `<details>`. Quando há mais de vinte listas, as quinze mais votadas ficam à vista e as restantes
   abrem-se. Nada sai da página: continua tudo no HTML, com a fonte junto de cada resultado.
4. **Pesquisa global** (`pesquisa.js`) de eleições, territórios e siglas, na página inicial e em
   qualquer página com `Ctrl K` ou `⌘K`. Lê três ficheiros que já existiam, só quando é usada.
   **Não pesquisa candidatos**: tem uma ligação para a página que o faz. O texto escrito não vai para
   o endereço nem para essa ligação. Sem script, o formulário da página inicial abre a pesquisa de
   territórios com o texto no endereço, como antes.
5. **Tema**: o do sistema por omissão, ou claro, ou escuro. A escolha guarda-se em `localStorage`, na
   chave `tema`, e nunca é enviada; voltar ao tema do sistema apaga-a. Só `tema.js` usa esse
   armazenamento, e um teste verifica-o. É um script clássico, lido antes do desenho da página, para o
   tema não piscar.
6. **Folha de estilos** com cada cor declarada uma vez para os dois temas (`light-dark()`). As paletas
   dos gráficos e dos mapas e o fundo das páginas não mudam, por isso as verificações dos ADR 0015 e
   0017 continuam a valer.
7. **Títulos com âncora** nos documentos, com as regras do GitHub: as ligações para uma secção passam
   a chegar a ela.
8. **Saber sempre onde se está**: passado o título, uma linha sob o cabeçalho diz a página e a secção
   que se está a ler, e os cabeçalhos das tabelas ficam à vista até ao fim da tabela. Uma tabela mais
   larga do que a página desliza para os lados dentro da sua caixa, onde nada se pode fixar à página:
   nessas, `fixos.js` põe uma cópia do cabeçalho, escondida de quem ouve a página, e a primeira coluna
   fica presa à esquerda. Sem script, as tabelas leem-se como antes.
9. **Página de um território** (`territorios.html#t=…`): abre com um cartão por órgão, com o ato mais
   recente, as três opções mais votadas, a abstenção e a fonte; depois, um órgão de cada vez, a evolução
   em gráfico e a tabela de todos os atos. Diz «mais votada», nunca «eleita» nem «vencedora», e mostra
   o empate onde o há. Não aparece nos cartões um órgão cujo último ato seja dez anos ou mais anterior
   ao mais recente do território; continua na escolha de órgão. O órgão escolhido fica no endereço
   (`&org=CM`), e os endereços antigos continuam a abrir.

Mantêm-se os endereços existentes, os documentos JSON, a política de conteúdo e a regra de não ter
dependências nem passo de compilação.

## Consequências

- Um navegador sem `light-dark()` ou sem `popover` (anteriores a 2024) mostra o conteúdo sem as cores
  ou sem o menu estreito.
- Os nomes correntes dos atos («Legislativas de 2025») estão escritos em `paginas.py` e em
  `logica.js`, e têm de mudar nos dois. O nome completo continua a ser o do conjunto de dados.
- As medições de acessibilidade e desempenho feitas com o desenho anterior deixaram de valer; as deste
  estão em [`objectives.md`](../quality/objectives.md).

## Alternativas consideradas

- **Pesquisar também candidatos na caixa global:** juntava numa caixa presente em todas as páginas os
  nomes que hoje só a página sem indexação mostra; ficou de fora.
- **Guardar o tema no endereço:** não guarda nada no navegador, mas perde-se a cada ligação e suja os
  endereços que se partilham.
