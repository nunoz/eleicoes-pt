# 0031 — Totais das presidenciais de 1976 a 1991, transcritos do mapa oficial

Estado: aceite (2026-12-28, por decisão do responsável do projeto). Executa o ponto 3 da decisão do
[ADR 0030](0030-estudo-das-digitalizacoes.md) e completa o [ADR 0029](0029-mapas-nacionais-da-cne.md).

## Contexto

O mapa oficial das presidenciais de 1976, 1980, 1986 (duas voltas) e 1991 é uma imagem do Diário da
República. Tem uma só linha de números, o total nacional com o estrangeiro, e o nome do eleito. Até aqui,
uma correção manual nunca podia dar um valor, e o projeto só tinha destes atos o escrutínio provisório.

## Decisão

1. **Os cinco mapas são transcritos** para `data/transcricoes/<ato>.yaml`, um ficheiro por ato, versionado.
   Leva só o que a página imprime. O que não está impresso fica vazio (`null`): o total de votos válidos
   de 1976 e a participação, que só o mapa de 1991 dá.
2. **É uma fonte própria**, `cne-mapa-transcrito`, com o título «transcrição de uma imagem, feita pelo
   projeto». Cada linha indica o ficheiro e a página. O escrutínio provisório fica ao lado, sem mudanças.
3. **A transcrição está presa ao ficheiro**: guarda o `sha256` da imagem lida. Se a CNE publicar outro
   ficheiro, a construção falha até alguém o voltar a ler.
4. **A construção confere e falha se não bater certo**: brancos, nulos e votos dos candidatos contra os
   votantes; votos dos candidatos contra o total de válidos impresso; cada percentagem impressa contra os
   votos; o eleito contra a maioria dos votos. As percentagens não são carregadas.
5. **As correções manuais (`data/overrides/`) continuam sem poder dar um valor.** Uma transcrição é a leitura de
   um documento oficial identificado; cada família de documentos a transcrever precisa de um ADR.

## Como se leu

Cada tabela foi lida na imagem, a 300 pontos por polegada, por um assistente de inteligência artificial
(Claude), e lida à parte pelo Tesseract. As duas leituras coincidem em todos os números de eleitores,
votantes e votos, à parte um traço da tabela que o Tesseract tomou por algarismo (1986, votantes) e um
total que não leu (1980, votos válidos); a soma confirma os dois. O número de inscritos é o único que
nenhuma soma confere, exceto em 1991, que imprime a participação: vale a concordância das duas leituras.

| ato | votantes | brancos + nulos + candidatos |
|---|---|---|
| 1976 | 4 881 125 | 4 881 125 |
| 1980 | 5 840 332 | 5 840 332 |
| 1986, primeira volta | 5 742 151 | 5 742 151 |
| 1986, segunda volta | 5 937 100 | 5 937 100 |
| 1991 | 5 098 768 | 5 098 768 |

## Consequências

- As treze voltas das presidenciais passam a ter o total definitivo, e as onze que elegeram alguém o nome
  do eleito em `cargo_publicado`.
- A Rectificação n.º 7/91 só muda a frase que declara o eleito («é proclamado eleito» passa a «é eleito»);
  não altera nenhum número e fica em nota.
- Em 1976 o mapa conta menos 4 499 votantes do que a folha do SGMAI. Ficam os dois valores.
- Os nomes dos candidatos ficam como o mapa os escreve, mesmo onde a grafia parece gralha. São as opções de voto
  e já faziam parte dos resultados ([privacy.md](../privacy.md)), mas passam a estar também no repositório.
