# 0009 — Estrangeiro, círculos que não são territórios e candidatos como opções

Estado: aceite (2026-12-24). Acrescenta ao [ADR 0002](0002-modelo-de-dados.md) e ao
[ADR 0008](0008-territorio-ao-longo-do-tempo.md); não substitui nenhum.

## Contexto

As folhas do SGMAI das presidenciais (1976–2026), das legislativas desde 2002, das europeias desde
2004 e das regionais trazem o que as autárquicas e as legislativas até 1999 não traziam:

- um **total global** (território nacional mais estrangeiro), o **estrangeiro** e, abaixo dele,
  continentes (ou os dois círculos «Europa» e «Fora da Europa»), países e consulados;
- nos Açores, **círculos por ilha** e um **círculo de compensação**, que não é um território;
- nas presidenciais, **candidatos** em vez de listas, e nenhuma atribuição de mandatos.

Nenhuma lista oficial de territórios cobre o estrangeiro tal como as fontes eleitorais o agrupam, e
os códigos que o SGMAI lhe dá mudaram de ato para ato (Europa é `81`, `810000` ou `800000`).

## Decisão

1. **Níveis novos** em `territorio.nivel`: `total`, `estrangeiro`, `continente`,
   `pais-estrangeiro`, `consulado`, `ilha` e `circulo`.
2. **`TOTAL` e `EST`** são territórios da aplicação, como `PT`, e só existem nos atos cujas fontes
   os imprimem. Não têm pai: o total global não é pai do país, para que a hierarquia nacional seja
   a mesma em todos os atos. A soma `total = país + estrangeiro` é verificada à parte
   (`soma-total`).
3. **Continentes, países, consulados e círculos sem território são definidos pela fonte**:
   identificador `SG-E<código>` (estrangeiro) ou `SG-C<código>` (círculo), `sistema = SGMAI`,
   método de ligação `fonte`. O identificador vale dentro do ato; **não identifica o mesmo lugar
   noutro ato**, porque os códigos mudam.
4. **Hierarquia no estrangeiro**: uma linha fica debaixo da linha de cima para que o seu código
   aponta, se todas as linhas desse nível encontrarem uma; se não, a fonte não imprime essa
   hierarquia e todas ficam debaixo de `EST`. Nunca se adivinha o continente de um país.
5. **O total de um ato regional é a região** (`PT-20` ou `PT-30`), chame-lhe a folha «Total»,
   «Resultados Globais» ou o nome da região.
6. **Um candidato presidencial é uma opção** (ADR 0002): o nome vai no campo `sigla` de
   `resultado_opcao`, tal como a fonte o imprime. É o único dado pessoal dessas linhas (ADR 0006).
   As amostras de teste usam nomes fictícios.
7. **Quem ganhou não é calculado.** As folhas das presidenciais não dizem quem foi eleito nem se
   houve segunda volta; isso vem do mapa oficial da CNE (Fase 3b). Cada volta é um ato.
8. **Validação por nível**: a soma dos territórios de um nível é comparada com o pai nível a nível
   (distritos e regiões contam juntos); o método de Hondt aplica-se onde o órgão elege — distrito,
   região e círculos do estrangeiro (AR), total global (PE), região (ALRAM), ilha (ALRAA). O
   círculo de compensação dos Açores tem mandatos e não tem votos próprios: não é comparado.

## Consequências

- As tabelas de atos sem estrangeiro não mudam.
- Comparar o estrangeiro entre atos exige uma correspondência que não existe; fica como lacuna em
  `docs/coverage.md`.
- O relatório de qualidade lista os territórios definidos pela fonte em `territorio-da-fonte`
  (informação) e deixa de os contar em `territorio-fora-da-referencia` (aviso).
