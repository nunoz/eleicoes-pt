# 0012 — Fontes em árvore de páginas, mapas em PDF e referendos

Estado: aceite (2026-12-24). Acrescenta ao [ADR 0001](0001-stack.md), ao
[ADR 0002](0002-modelo-de-dados.md), ao [ADR 0004](0004-fontes-e-proveniencia.md) e ao
[ADR 0005](0005-armazenamento-e-distribuicao.md); não substitui nenhum.

## Contexto

Os referendos nacionais não têm folhas de cálculo. O de 2007 só existe, abaixo do país, no sítio de
resultados do SGMAI, que é uma árvore de 4 589 páginas estáticas: uma para o país e uma por
distrito ou região, concelho e freguesia. Os resultados definitivos dos três referendos (dois em
1998 e um em 2007) só existem nos mapas oficiais da CNE, que são páginas do Diário da República em
PDF com texto.

O manifesto tem uma entrada por ficheiro descarregado. Com uma entrada por página passaria o limite
de 1 MB que o repositório impõe a qualquer ficheiro e as restantes fontes deixariam de se ler nele.

## Decisão

### Fontes em árvore de páginas

1. Uma fonte publicada como árvore de páginas pequenas é descarregada a partir da primeira página.
   As ligações a seguir são dadas pelo leitor da própria fonte (uma função pura: nome e bytes da
   página, nomes das páginas seguintes), nunca por uma lista escrita à mão.
2. O descarregamento usa o mesmo cliente das outras fontes: anfitrião autorizado, `robots.txt`,
   intervalo entre pedidos. Só segue páginas da mesma pasta, com nomes simples (`[A-Za-z0-9_-]`
   e `.html`), até 500 kB cada e até um número máximo de páginas fixado no catálogo.
3. Enquanto a árvore não está completa, as páginas ficam ao lado do arquivo, em
   `<arquivo>.paginas/`, para que um descarregamento interrompido continue de onde parou. **Uma
   página que falhe faz falhar o descarregamento**; o arquivo só é escrito com a árvore completa e
   a pasta é então apagada.
4. As páginas são guardadas num único ZIP, escrito sempre da mesma maneira (nomes ordenados, datas
   fixas): as mesmas páginas dão os mesmos bytes. O manifesto tem **uma entrada**, a do arquivo,
   com o endereço da primeira página, a data, o tamanho e o SHA-256.
5. O leitor confere a árvore: todas as páginas anunciadas nos menus estão no arquivo, nenhuma está
   a mais, e cada página é do território que o seu nome diz.

### Mapas em PDF

6. Os PDF com texto leem-se com `pypdf` (licença BSD de três cláusulas), sem ferramentas externas.
7. Os PDF da CNE vêm cifrados com palavra-passe vazia e permissões que autorizam a cópia do texto
   (impressão e cópia sim, alteração não). O `pypdf` precisa de `cryptography` para os abrir. Não
   se tenta nenhuma palavra-passe: um PDF que a exija não é lido e o ato fica sem essa fonte.
8. Um PDF só de imagem não é lido por este caminho.

### Referendos

9. Um referendo é um ato de tipo e órgão `REF`, com identificador `ref-<data>`. As respostas
   («Sim», «Não») são opções sem mandatos, como os candidatos presidenciais (ADR 0009).
10. Um ato pode não ter nenhum território abaixo do país: é o caso dos dois referendos de 1998, de
    que só existe o mapa oficial, com uma linha.
11. O mapa de 8 de novembro de 1998 tem duas perguntas. Carrega-se a de alcance nacional, cujo
    texto fica em nota. Os resultados da pergunta de alcance regional, por cada uma das oito regiões
    propostas, não se carregam: essas regiões nunca existiram e não há território a que os ligar.
12. As páginas do sítio de 2007 são as do comparativo com o referendo de junho de 1998. A coluna de
    1998 é calculada pelo sítio sobre as freguesias de 2007 que têm valores em 1998; acima da
    freguesia não é o resultado de 1998 de nenhum território. **Não é lida.**
13. Na linha do mapa oficial os milhares vêm separados por espaços e não há marca entre inscritos
    e votantes. A separação aceite é a única em que inscritos menos votantes dá o número de não
    votantes que o mapa imprime; nenhuma ou mais do que uma faz falhar a leitura.

## Consequências

- O manifesto deixa de ter uma linha por página descarregada. Quem quiser reconstruir o arquivo
  corre o mesmo descarregamento; o SHA-256 serve para verificar a cópia local, e pode não coincidir
  com o de outro descarregamento se o servidor alterar as páginas (o do SGMAI junta-lhes um script
  de medição).
- O descarregamento do referendo de 2007 demora mais de uma hora, a um pedido por segundo.
- O projeto ganha duas dependências (`pypdf` e `cryptography`), ambas de licença permissiva.
- Os referendos de 1998 ficam só com o total nacional; o grão mais fino é lacuna em
  `docs/coverage.md`.

## Alternativas consideradas

- **Uma entrada de manifesto por página:** 4 589 entradas, cerca de 1,5 MB.
- **Lista fixa de páginas no catálogo:** teria de ser copiada dos menus do sítio à mão ou por um
  passo à parte; seguir os menus dá o mesmo resultado e confere-se a si próprio.
- **Ler a coluna de 1998 ao nível da freguesia:** daria um ato sem totais e com as freguesias
  extintas ou destacadas desde 1998 em falta. Fica registado como possibilidade em
  `docs/coverage.md`.
- **`pdftotext` (poppler):** ferramenta externa, fora do ambiente bloqueado pelo `uv.lock`.
