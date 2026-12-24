# 0010 — Apuramento definitivo por círculo eleitoral

Estado: aceite (2026-12-24). Acrescenta ao [ADR 0002](0002-modelo-de-dados.md), ao
[ADR 0004](0004-fontes-e-proveniencia.md), ao [ADR 0007](0007-territorio-e-validacao.md) e ao
[ADR 0009](0009-estrangeiro-circulos-e-opcoes.md); não substitui nenhum.

## Contexto

Para cada eleição da Assembleia da República desde 1976 a CNE publica um **quadro de resultados
por círculo eleitoral** em folha de cálculo: inscritos, votantes, brancos, nulos, votos e mandatos
de cada lista, e os totais. É o apuramento definitivo e inclui os círculos da emigração, que as
folhas do SGMAI só trazem desde 2009. Não desce abaixo do círculo.

Até aqui um ato tinha o definitivo nos mesmos níveis que o provisório (autárquicas). Com o quadro,
o definitivo existe só nos círculos e no total, e o provisório continua a ser a única fonte por
concelho e freguesia.

## Decisão

1. **O quadro é uma fonte do ato** (`cne-quadro`, oficial, definitiva) com linhas nos níveis
   `distrito`, `regiao`, `continente` (os dois círculos da emigração) e `total`. Em `resultado`,
   essas linhas passam a ser as do quadro; o país, os concelhos, as freguesias e os consulados
   mantêm o provisório. Cada linha diz o seu `apuramento` e a sua `fonte_id`; **as somas entre
   níveis só são comparadas dentro da mesma fonte**.
2. **Os círculos ligam-se ao território pelo nome.** O número que o quadro dá a cada círculo não é
   um código de território. Os quatro distritos insulares de 1976 (Angra do Heroísmo, Horta, Ponta
   Delgada, Funchal) não existem em nenhuma lista posterior: são territórios definidos pela fonte
   (`CN<número>`, nível `distrito`) e ficam listados em `territorio-fora-da-referencia`.
3. **Um círculo da emigração é o território que outra fonte do mesmo ato já definiu com o mesmo
   nome** (método `nome`); se nenhuma o definiu, é definido pelo quadro (`CN-E<número>`, sob `EST`).
   Continua a não identificar o mesmo lugar noutro ato (ADR 0009).
4. **Não há tabela `mandato_circulo`** (prevista no ADR 0002): os mandatos por círculo são
   `resultado_opcao.mandatos` nos níveis em que se atribuem mandatos. O total de mandatos de uma
   linha (`resultado.mandatos`) só existe quando a fonte o imprime; a linha do total global, quando
   vem do quadro, pode não o ter.
5. **Validação**:
   - `sem-definitivo` passa a olhar para os níveis em que alguma fonte definitiva do ato tem
     linhas, em vez dos níveis de cobertura do órgão;
   - `soma-circulos` e `soma-circulos-listas` (avisos): o total de uma fonte é comparado com a soma
     dos seus círculos, na participação e nos votos e mandatos de cada lista.
6. **Leitura do quadro**: um traço é «nada» — uma lista com traço nos votos não concorreu nesse
   círculo e não tem linha; um traço nos mandatos de uma lista com votos é zero mandatos; uma
   célula vazia é um valor que o quadro não dá. «c.r.» (candidatura rejeitada) não gera linha e
   fica em nota. Um número escrito como texto com espaços nos milhares («15 526») é lido como esse
   número. O quadro de 1976 dá brancos e nulos juntos: a linha fica sem um e sem outro e o valor
   conjunto fica em nota da fonte. Percentagens, abstenção e votos validamente expressos não são
   lidos.

## Consequências

- As legislativas passam a ter mandatos definitivos por círculo e os círculos da emigração de 1976
  a 2005, que não estavam carregados.
- Os quadros não fecham sempre: há linhas em que os votos não somam aos votantes, totais que não
  são a soma dos círculos e, em 1983, um mandato a mais no círculo de Fora da Europa. Ficam como a
  CNE os publica, listados nos relatórios de qualidade.
- Quem soma níveis diferentes de `resultado` mistura apuramentos; `resultado_fonte` tem as séries
  completas de cada fonte.

## Alternativas consideradas

- **Guardar o quadro numa tabela própria**: duplicaria `resultado` e `resultado_opcao` com outro
  nome e obrigaria o site a conhecer duas formas do mesmo dado.
- **Ligar os círculos pelo número**: os números de 1 a 18 coincidem com os códigos de distrito por
  acaso da ordem alfabética; de 19 em diante não coincidem com nada.
- **Tratar os distritos insulares de 1976 como as regiões**: três círculos não são uma região, e
  Funchal só coincide com a Madeira porque o distrito tinha os mesmos concelhos.
