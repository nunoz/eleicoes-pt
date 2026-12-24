# 0008 — Território ao longo do tempo

Estado: aceite (2026-12-24). Substitui a regra 3 da «Ligação de uma linha» do
[ADR 0007](0007-territorio-e-validacao.md); o resto desse ADR mantém-se.

## Contexto

O ADR 0007 foi escrito para as autárquicas de 2017 e 2021, em que a lista do INE e as fontes têm
exatamente os mesmos territórios. A carga das autárquicas de 1976 a 2013 e de 2025 mostrou o que
muda com o tempo:

- **Não há uma lista por ato.** O INE publica a divisão administrativa em sete datas (1960, 1970,
  1981, 1991, 2001, 2011, 2021), lado a lado e alinhadas por território, e a revisão de 2025 num
  ficheiro próprio. Entre duas datas criaram-se e extinguiram-se freguesias e concelhos.
- **O SGMAI usa nas ilhas, até 2005, os códigos dos distritos insulares extintos em 1976** (19
  Angra do Heroísmo, 20 Horta, 21 Ponta Delgada, 22 Funchal). Nas listas do INE de 1981 e 1991 os
  códigos 21 e 22 são ilhas dos Açores: `2101` é Lagoa no SGMAI e Vila do Porto no INE.
- **O SGMAI numerou algumas freguesias novas de outra forma que o INE.** Há pares com os códigos
  trocados (em Odemira, `021116` e `021117`) e freguesias com outro número.
- **Os códigos dos totais mudam de ano para ano.** O total nacional é `230000` em 1976, `000000` em
  2001, `500000` desde 2009 e `8100` em 2025; `210000` é o distrito de Ponta Delgada em 1976 e os
  Açores de 1979 a 1997.
- Há territórios que uma fonte dá e nenhuma lista do INE tem (a freguesia da Amadora em 1976, os
  quatro distritos insulares de 1976).

## Decisão

**Lista de referência de um ato.** É a primeira lista do INE posterior ao ato: 1981 para 1976 e
1979; 1991 para 1982 a 1989; 2001 para 1993 a 2001; 2011 para 2005 e 2009; 2021 para 2013 a 2021; a
revisão de 2025 para 2025. Como se criaram muito mais freguesias do que se extinguiram, essa lista
tem quase todos os territórios do ato com o código que o ato usou. O identificador de um território
num ato é o seu código nessa lista.

**Tabela `territorio` de um ato.** Só tem os territórios a que alguma linha de uma fonte foi ligada,
e os seus ascendentes. Um território criado depois do ato não entra.

**Ligação das linhas**, por fonte, órgão e nível, em conjunto e em dois passos:

1. Fica ligada pelo código a linha cujo código existe na lista, ao nível certo e debaixo do pai
   certo, com o mesmo nome. Fica ligada **pelo nome** a linha cujo nome é o de um único território
   do pai, quando o código não existe ou é de outro território: **o nome prevalece sobre o código**.
   Um nome que corresponda a dois territórios é erro.
2. Das linhas cujo nome não corresponde a nada, fica com o seu código a que tiver um código válido
   que nenhuma outra linha reclamou (o nome difere só na grafia; a diferença fica registada). As
   restantes estão fora da lista.

Duas linhas nunca ficam ligadas ao mesmo território: isso é erro.

**Códigos dos distritos de 1970.** Um ficheiro do SGMAI que tenha concelhos com prefixo 19 ou 20 usa
esses códigos em todas as ilhas. Cada código com prefixo 19 a 22 é traduzido pela coluna de 1970 da
mesma linha da lista do INE (`metodo = codigo-1970`); nunca é procurado diretamente na lista.

**Linhas fora da lista.**

- Uma freguesia é procurada, por código e nome iguais, nas listas do INE das outras datas, da mais
  próxima para a mais distante (`metodo = outra-data`): é o caso das freguesias dos concelhos de
  Vizela, Trofa e Odivelas em 1993 e 1997, quando ainda pertenciam a outros concelhos.
- Se não existir em nenhuma, o território é definido pela própria fonte (`metodo = fonte`): fica com
  o código da fonte precedido de `SG` (SGMAI) ou `CN` (CNE), o sistema da fonte e o nome que ela
  imprime. Os distritos insulares de 1976 ficam assim, debaixo do país.
- Um **concelho** que a lista não tenha, por código ou por nome, é erro: não se cria.

Todos estes casos são listados no relatório de qualidade como aviso
(`territorio-fora-da-referencia`).

**Linhas de total.** País e regiões autónomas reconhecem-se pelo nome («Território Nacional»,
«Açores», «Madeira») e ligam-se a `PT`, `PT-20` e `PT-30` (`metodo = agregado`). O código impresso
fica guardado em `territorio_alias`.

**Contagens de controlo.** O número de concelhos e de freguesias esperado em cada ato antes de 2013
é o da linha nacional dos ficheiros do SGMAI, a única contagem publicada para o ato. A construção
falha se as fontes cobrirem outro número.

**Listas.** A chave de uma lista numa linha é a sigla tal como impressa. Duas siglas que só diferem
na grafia («PS - PAN» e «PS-PAN» no total nacional de 2025) ficam separadas, como na fonte, e são
listadas. Votos atribuídos a uma lista sem nome (14 linhas em 2025) ficam com a sigla vazia. O total
nacional repetido no fim de outras folhas (2009) guarda-se uma vez, depois de verificado que os
valores coincidem.

## Consequências

- As catorze autárquicas ficam ligadas a listas oficiais sem nenhum código inventado; cada ligação
  diz como foi feita.
- O mesmo território pode ter identificadores diferentes em atos diferentes (as ilhas mudam de
  código em 1981 e em 2001; as freguesias em 2013 e em 2025). A comparação entre atos precisa da
  tabela `territorio_correspondencia` (ADR 0002), que sai das linhas alinhadas do ficheiro do INE e
  das correspondências de 2013 e 2025, e fica para a fase do site.
- Um território definido pela fonte pode ser um território do INE escrito de outra maneira. O
  relatório lista-os para revisão; uma correção entra por `data/overrides/`.
- A soma dos concelhos de uma região não é verificada: os concelhos das ilhas pendem da ilha, que
  as fontes eleitorais não apresentam.

## Alternativas consideradas

- **Lista anterior ao ato:** faltariam as freguesias criadas entretanto, muito mais numerosas do que
  as extintas.
- **Falhar quando código e nome discordam** (regra anterior): travaria todos os atos de 1982 a 2005
  por causa da numeração própria do SGMAI, em casos em que o nome identifica o território sem
  ambiguidade.
- **Aceitar sempre o código:** ligaria Lagoa a Vila do Porto e trocaria freguesias em Odemira.
- **Semelhança de nomes** (distância de edição): não é determinística nem auditável.
