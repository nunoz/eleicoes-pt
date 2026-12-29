# 0037 — Painel lateral, um órgão de cada vez e tabelas recolhidas

Estado: aceite (2026-12-29). Altera os pontos 3 e 7 do
[ADR 0024](0024-organizacao-pesquisa-e-tema-do-sitio.md): a página de um ato e a disposição dos documentos.

## Contexto

O responsável reparou que algumas tabelas estavam mal apresentadas, que em várias páginas era preciso
percorrê-las para saber o que tinham e que os textos longos ocupavam demasiado espaço. Medido a 1366 px
de largura: a página das autárquicas de 2021 tinha 9 600 px de altura, com três tabelas nacionais de
quinze linhas antes da consulta por território; na consulta das presidenciais de 2026 a nota da fonte,
com cerca de 1 500 caracteres, empurrava a tabela de votos para fora do primeiro ecrã; a página de
cobertura tinha 34 000 px e tabelas de oito colunas a rolar de lado numa coluna de 734 px, ao lado de um
índice quase vazio.

## Decisão

1. **Painel lateral para o que é longo.** Um texto que não cabe no seu lugar abre num painel à direita,
   feito com `popover`: abre e fecha sem script, com Esc ou com um toque fora, e respeita a política de
   segurança de conteúdos. Não se usam dicas ao passar o rato, que não servem um ecrã de toque nem um
   texto de mil caracteres. Um navegador sem `popover` mostra o texto onde está escrito.
2. **Notas das fontes cortadas a duas linhas** quando passam de 220 caracteres, com «Ler a nota
   completa». O texto é o da fonte, igual nas duas formas; o corte é só da folha de estilos.
3. **Uma frase de introdução** nas páginas de territórios, partidos e candidatos; o resto fica em «Sobre
   esta página». A página de candidatos, antes de se escrever um nome, diz quantos atos têm nomes, por
   tipo de eleição: contagens, nunca nomes ([ADR 0006](0006-dados-pessoais.md)).
4. **Página de um ato:** abre com o que tem (órgãos, territórios com resultados, candidaturas, fontes,
   relatório), cada facto uma ligação. Com vários órgãos mostra um de cada vez, por separadores, e o
   endereço guarda qual (`#org-cm`). Ficam à vista as oito listas mais votadas, em vez de quinze. Sem
   script os órgãos seguem-se uns aos outros, como antes.
5. **Documentos com uma só coluna lateral:** o índice da página passa para baixo das páginas da secção, e
   o texto fica com a largura de que as tabelas precisam. Uma tabela com mais de vinte linhas fica
   recolhida sob o seu título, com o número de linhas; o título fica de fora, para as ligações.
6. **A cobertura abre com os atos carregados**, por tipo de eleição, cada um uma ligação à sua página. A
   lista é gerada dos atos que o sítio tem; `docs/coverage.md` não muda e continua a ser quem diz o que
   falta.
7. **Tabelas de poucas colunas curtas** (territórios encontrados, territórios com listas) têm a largura do
   que mostram, não a da página.

## Consequências

- Uma tabela recolhida não é encontrada pela pesquisa do navegador em todos os motores; abre-se primeiro.
- O separador de um órgão esconde os outros a quem tem script; continuam no HTML, para quem não tem e
  para os motores de busca.
- O índice de uma página longa deixa de estar sempre à direita; em ecrãs estreitos fica como estava.

## Alternativas rejeitadas

- **Dicas ao passar o rato:** falham no toque e no teclado e não aguentam textos longos.
- **Abrir a nota no lugar:** empurra a tabela para baixo, que é o problema de partida.
- **Tirar o resumo nacional da página do ato e deixar só a consulta:** a página ficava sem resultados
  para quem não tem script.
- **Encurtar a prosa de `docs/coverage.md`:** o documento também se lê no repositório, e o problema era a
  apresentação.
