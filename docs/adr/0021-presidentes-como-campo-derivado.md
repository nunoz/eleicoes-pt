# 0021 — Presidentes de câmara e de junta como campo derivado

Estado: aceite (2026-12-26). Concretiza a regra dos campos derivados do
[ADR 0002](0002-modelo-de-dados.md) e acrescenta um campo derivado à lista de dados pessoais do
[ADR 0006](0006-dados-pessoais.md). O ponto 3 do [ADR 0011](0011-candidaturas-e-pessoas.md)
(«nunca se deduz um eleito da ordem na lista e dos mandatos») mantém-se sem alteração.

## Contexto

Nenhuma fonte carregada publica, como coluna, quem é o presidente da junta de freguesia; para a
câmara municipal, só os sítios de resultados do SGMAI de 2017 a 2025 marcam a lista que tem o
presidente e dão o primeiro nome dessa lista. A lei diz quem é:

- **Câmara municipal:** «o primeiro candidato da lista mais votada» (Lei n.º 169/99, de 18 de
  setembro, artigo 57.º, n.º 1).
- **Junta de freguesia:** nas freguesias com mais de 150 eleitores, «o cidadão que encabeçar a lista
  mais votada na eleição para a assembleia de freguesia»; nas restantes, quem o plenário de cidadãos
  eleitores eleger (artigo 24.º, n.º 1, e artigo 21.º).

O texto foi lido em 2026-12-26 na versão consolidada da Procuradoria-Geral Distrital de Lisboa
(10.ª versão, Lei n.º 69/2021), que não é fonte de dados do projeto: serve só para citar a regra.

Os mapas oficiais da CNE das autárquicas de 2013, 2017, 2021 e 2025 dão, na mesma fonte, os votos de
cada lista e os eleitos de cada lista pela sua ordem. É o que a regra precisa.

## Decisão

1. **Tabela própria, `cargo_derivado`**, uma por ato: `ato_id`, `orgao`, `territorio_id`, `cargo`
   (`presidente-da-camara` ou `presidente-da-junta`), `candidatura_id`, `sigla_chave`, `sigla`,
   `votos`, `fonte_id` e `regra`. Não é uma tabela de factos de fonte: não tem `fonte_local`, e
   `fonte_id` diz de que fonte são as linhas de que se partiu. Nada é escrito em `candidatura`.
2. **A regra** (`primeiro-eleito-da-lista-mais-votada`): parte-se de **uma só fonte** que dê, para o
   órgão e o território, os votos das listas e os eleitos pela ordem da lista. O cargo é da
   candidatura que essa fonte dá como eleita em primeiro lugar na lista com mais votos. Nunca se
   juntam os votos de uma fonte aos nomes de outra.
3. **Não se deduz nenhum eleito.** A pessoa já é dada como eleita pela fonte, na primeira posição da
   sua lista; o que o projeto deriva é o cargo que a lei lhe atribui. O ADR 0011 continua a valer:
   a ordem na lista e os mandatos não fazem de ninguém eleito.
4. **Não se deriva nada**
   - onde duas listas têm o mesmo número de votos, o mais alto;
   - onde a fonte deixa sem votos uma lista do território: a mais votada das restantes pode não
     ser a mais votada;
   - onde a fonte não nomeia o primeiro eleito da lista mais votada: um nome retirado a pedido do
     titular, ou uma lista escrita de forma diferente no quadro dos votos e no dos eleitos da mesma
     fonte (as siglas não são corrigidas, [ADR 0007](0007-invariantes-e-validacao.md));
   - nas freguesias com plenário de cidadãos eleitores, que não têm lista;
   - onde a fonte dos eleitos não dá os votos do território.
   A verificação `presidente-por-derivar` conta estes casos no relatório do ato, que mostra os
   primeiros quinze; as freguesias com plenário estão em `eleitos-sem-lista`. A regra segue a
   fonte e não o número de eleitores: há presidente derivado onde o mapa dá uma lista com eleitos,
   mesmo que a freguesia tenha 150 eleitores ou menos no dia da eleição. Uma lista com eleitos e
   sem linha de votos com a mesma grafia não impede a derivação e fica em `candidatos-sem-lista`.
5. **O que o campo diz e o que não diz.** Diz quem a lei designa pelo apuramento da eleição. Não diz
   quem tomou posse nem quem exerceu o cargo: uma renúncia, uma morte ou uma substituição
   (artigo 79.º) não constam de nenhuma fonte carregada.
6. **O presidente que o sítio do SGMAI marca fica como está**, na sua própria linha de
   `candidatura`. A verificação `presidente-derivado-outra-fonte` (aviso) lista os concelhos em que
   a lista ou o nome diferem do derivado; nenhuma das duas linhas é alterada.
7. **Verificações.** `cargo-derivado` (erro): cada cargo aponta para uma candidatura eleita, na
   primeira posição, da mesma fonte, órgão, território e lista; essa lista é a única com mais votos
   na fonte e nenhuma outra está sem votos; o cargo é o do órgão; e há no máximo um por órgão e
   território. `presidente-por-derivar` (informação) e `presidente-derivado-outra-fonte` (aviso):
   esta compara o derivado com o primeiro nome eleito de outra fonte e avisa quando a lista está
   escrita de outra forma ou os nomes têm menos de duas palavras de quatro ou mais letras em
   comum. Nenhuma escreve nomes. Numa fonte com nomes retirados a pedido, `presidente-por-derivar`
   só conta os territórios em que falta o primeiro eleito da lista mais votada, sem os nomear:
   o território e a lista apontariam para quem pediu a retirada.
8. **Dados pessoais.** O cargo é um dado sobre uma pessoa que nenhuma fonte carregada publica nesta
   forma. Passa a ser o único campo derivado da lista do ADR 0006, por decisão do responsável de
   2026-12-26, com estes limites: deriva só de campos já publicados (lista, posição, eleito, votos);
   é calculado depois de aplicada a lista de supressão, pelo que um nome retirado não tem cargo; vai
   no arquivo de candidaturas e nas páginas de listas, que ficam fora da indexação
   ([ADR 0020](0020-publicacao-das-listas-de-candidatos.md)); e é sempre mostrado à parte do quadro
   da fonte, com a indicação «campo derivado pelo projeto».

## Consequências

- Todos os atos passam a ter a tabela, vazia onde não há mapa com votos e eleitos. Um ato construído
  antes desta decisão tem de ser reconstruído: o sítio e a validação recusam-no.
- Só as autárquicas de 2013 a 2025 têm presidentes derivados. Para 1976 a 2009 não há fonte
  carregada com os eleitos pela ordem da lista (ver `docs/coverage.md`).
- Uma lista escrita de duas formas na mesma fonte deixa o território sem presidente derivado, em vez
  de o projeto adivinhar que é a mesma lista.
- O número de presidentes por ato e os casos por derivar estão em `docs/quality/objectives.md` e nos
  relatórios de cada ato.

## Alternativas rejeitadas

- **Escrever o cargo em `candidatura`:** misturava um campo derivado com as linhas da fonte.
- **Usar os votos da linha canónica (`resultado_opcao`) com os eleitos de outra fonte:** juntava
  duas fontes numa conclusão que nenhuma delas suporta sozinha.
- **Derivar da lista com mais mandatos:** a lei fala da lista mais votada, não da que tem mais
  mandatos.
- **Derivar do primeiro candidato das listas dos sítios do SGMAI:** essas listas só dizem que é
  eleito o da lista que o sítio marca; o projeto guarda essa marca como dado da fonte e compara-a.
