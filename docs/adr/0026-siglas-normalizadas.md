# 0026 — Siglas normalizadas de partidos, coligações e grupos de cidadãos

Estado: aceite (2026-12-28). Concretiza as tabelas `partido` e `opcao_componente`, a sigla normalizada
e o tipo de lista previstos no [ADR 0002](0002-modelo-de-dados.md). Mantém o
[ADR 0007](0007-territorio-e-validacao.md): as siglas das fontes não são corrigidas.

## Contexto

A sigla de uma lista é a que cada fonte escreve. Isso tem dois efeitos:

- **um partido tem várias siglas:** `B.E.` e `BE`, `PCP-PEV`, `PCP/PEV` e `CDU`; a mesma coligação
  aparece com outra ordem ou outro separador (`PS - PAN`, `PS-PAN` e `PS.PAN` no mesmo ato);
- **uma sigla tem várias listas:** `MI` é um grupo de cidadãos diferente em cada concelho, e `NC` é
  um partido e, em Soure (2025), um grupo.

Foi analisada a normalização do projeto de origem: uma tabela de trocas exatas, que substitui a sigla
publicada, e um tipo de lista deduzido da sigla. Não serve tal como está: perde o que a fonte
escreveu, junta grupos de concelhos diferentes e toma por grupos de cidadãos os partidos que não
conhece (UDP, APU, PRD, entre outros). Aproveitam-se dois princípios: o tipo dado pela fonte prevalece,
e uma coligação lê-se partindo a sigla pelos nomes dos partidos.

## Decisão

1. **A sigla publicada não muda.** `sigla` e `sigla_chave` ficam como estão em todas as tabelas. A
   normalização é derivada, em tabelas próprias em `data/processed/_partidos/`, construídas por
   `just siglas`.
2. **O tipo que a fonte dá é guardado.** O mapa oficial da CNE (autárquicas de 2013 a 2025) separa em
   colunas as coligações e os grupos de cidadãos. `resultado_opcao_fonte` e `resultado_opcao` ganham
   `tipo_lista` (`coligacao` ou `grupo`), vazio onde a fonte não o diz.
3. **Registo de partidos** em `src/eleicoes_pt/partidos.yaml`, escrito à mão e com a fonte de cada
   entrada. A forma canónica é a do registo do Tribunal Constitucional (`B.E.`, `R.I.R.`, `PPD/PSD`);
   para um partido extinto, a da CNE ou a dos próprios atos. As outras grafias são listadas uma a uma
   e comparadas exatamente, com maiúsculas e minúsculas.
4. **Uma mudança de sigla é uma sucessão, não uma fusão.** `CDS-PP` sucede a `CDS`, `ADN` a `PDR`, `E`
   a `PNR`: são entradas diferentes ligadas por `sucede_a`, onde uma página oficial o diz. Quem
   compara atos decide se as junta.
5. **Uma coligação é o conjunto dos seus partidos**, sem contar a ordem nem o separador. A ordem em
   que se mostram é a do registo, por data, e não diz quem a lidera. As que têm nome próprio (AD, APU,
   CDU, FEPU, FRS) têm os partidos e a vigência no registo; sem fonte para os partidos, ficam vazios.
6. **Um grupo de cidadãos só tem identidade dentro de um ato e de um concelho.** Nunca é ligado a
   outro ato ou concelho pela sigla. Se a mesma sigla tiver mais do que uma denominação no concelho,
   sabe-se que é um grupo e não qual. Os rótulos das folhas antigas (`G.CID.`, `I`, `II`…) dizem o
   tipo e nenhuma identidade: em 2013, onde há as duas fontes, os numerais correspondem, pelos votos,
   a listas a que o mapa da CNE dá sigla própria.
7. **Consulta.** `lista_identidade` tem uma linha por ato e sigla (`concelho_id` vazio) e outra por
   concelho onde a sigla é de um grupo ou de outra lista. Lê-se primeiro a do concelho. `base` diz de
   onde vem o tipo: `fonte`, `registo` ou `rotulo`.
8. **O que não se sabe fica por classificar.** Uma sigla que nem a fonte nem o registo explicam fica
   sem tipo, nunca «grupo» por omissão. Fora das autárquicas só concorrem partidos e coligações: aí,
   uma sigla fora do registo faz falhar a construção.
9. **Nada é somado.** As linhas de resultados continuam separadas como na fonte.

## Consequências

- Os atos têm de ser construídos outra vez, para ganharem `tipo_lista`; os valores não mudam.
- Depois de construir um ato, `just siglas` tem de correr de novo. O arquivo de resultados de uma
  versão passa a exigir estas tabelas.
- Um partido novo pede uma entrada no registo antes de o ato ser carregado.
- O relatório ([`quality/siglas.md`](../quality/siglas.md)) conta os grupos sem escrever as siglas,
  porque algumas são o nome de uma pessoa.
- O sítio ainda usa a sigla publicada nas séries, nas cores e nos filtros; muda num lote próprio.
- A ligação de pessoas ([ADR 0011](0011-candidaturas-e-pessoas.md)) continua a usar `sigla_chave`.

## Alternativas consideradas

- **Substituir a sigla na construção:** simples, mas perde o que a fonte escreveu.
- **Tirar os pontos e a pontuação a todas as siglas:** junta grupos diferentes (`M.I.` e `MI`) e não
  distingue o ponto de uma abreviatura do que separa os partidos de uma coligação.
- **Agrupar em famílias políticas:** contar uma coligação do PS com o CDS como «PS» é uma escolha
  política que não cabe num conjunto de dados.
- **Ligar os numerais do SGMAI às siglas do mapa pelos votos iguais:** provável, mas seria uma
  dedução sobre cada lista.
