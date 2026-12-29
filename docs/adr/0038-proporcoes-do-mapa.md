# 0038 — Mapa à medida do território, com as ilhas mais próximas

Estado: aceite (2026-12-29). Altera o ponto 4 do tratamento da fonte e a secção «No sítio» do
[ADR 0017](0017-mapas-com-a-caop.md); o resto mantém-se.

## Contexto

O mapa ocupava sempre a mesma caixa, fosse qual fosse o território: 920 × 624 píxeis num ecrã de
1280 × 800. Um só concelho aparecia do tamanho do país. No mapa do país, o continente usava 44 % da
largura da folha: os grupos central e oriental dos Açores vinham juntos no mesmo quadro da CAOP, com
cerca de 150 km de mar entre eles, e esse vazio encolhia tudo o resto.

## Decisão

1. **A altura do mapa depende do que mostra.** Grande para o país, uma região autónoma ou mais de 30
   territórios; média para 2 a 30; pequena para um só. É um limite: num ecrã estreito manda a largura.
2. **A caixa tem a forma do que está desenhado**, sem faixas vazias dos lados.
3. **Os Açores são dispostos em três grupos** (ocidental, central e oriental), numa coluna ao lado do
   continente, com a Madeira por baixo. O grupo de cada ilha vem do código de distrito que a CAOP lhe dá;
   uma ilha sem grupo conhecido pára a construção.
4. **A escala é a mesma em todo o mapa** e, dentro de cada grupo, as distâncias entre ilhas são as reais.
   Um mapa que junta grupos di-lo por baixo, agora também no dos Açores.

As formas, os códigos e os atos desenhados não mudam: só muda o lugar das ilhas na folha.

## Alternativas rejeitadas

- **Um limite de altura igual para todos.** Mais simples, mas um concelho continuava do tamanho do país.
- **Ilhas em caixas com outra escala.** Continua rejeitada pelo motivo do ADR 0017: diz áreas falsas.
