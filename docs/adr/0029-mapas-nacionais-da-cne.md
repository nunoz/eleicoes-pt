# 0029 — Mapas nacionais da CNE: deputados, total definitivo e Presidente eleito

Estado: aceite (2026-12-28). Completa o [ADR 0010](0010-definitivo-por-circulo.md), o
[ADR 0020](0020-publicacao-das-listas-de-candidatos.md) e o
[ADR 0027](0027-presidentes-de-camara-publicados-pela-cne.md).

## Contexto

Para as eleições nacionais, a CNE publica cópias do mapa oficial do Diário da República. Foram abertos
os das legislativas de 1976 a 2025, das europeias de 1987 a 2024 e das presidenciais de 1976 a 2026:

- **com texto legível**: legislativas e europeias desde 1999, presidenciais desde 1996, e as relações de deputados europeus (`ce_pe{ano}.pdf`) de 1987 a 2004;
- **só imagem, ou com um OCR que troca letras**: Constituinte de 1975, legislativas de 1976 a 1995,
  presidenciais de 1976 a 1991, e os mapas das europeias de 1987, 1989 e 1994.

Nenhum mapa das presidenciais ou das europeias divide os votos por território: dão uma linha para o
total nacional. Para as europeias desde 1999, a CNE publica ainda uma página com os números da ata do
apuramento geral por distrito, região autónoma e estrangeiro (`{ano}_pe_resultados_distrito.pdf`).

## Decisão

1. **Legislativas de 1999 a 2019: só os deputados.** Os resultados destes mapas são os do quadro da
   CNE, já carregado (ADR 0010). Os 230 deputados ficam ligados ao círculo. De 2022 em diante os sítios
   do SGMAI já dizem quem foi eleito.
2. **Europeias: o total definitivo, os distritos e os deputados.** O total vem dos mapas desde 1999, e
   os votos por distrito, região e estrangeiro da página da ata do apuramento geral, que é outra fonte
   (`cne-quadro-europeu`). As duas imprimem o mesmo total; a linha escolhida é a do mapa publicado, que
   tem os mandatos. Os deputados vêm da relação de 1987 a 1999 e do mapa de 2004 a 2014. Em 1999 e em
   2004 os dois ficheiros nomeiam as mesmas pessoas: só um deles é lido, para não as contar duas vezes.
3. **Presidenciais: o total definitivo e o eleito.** O eleito é o nome que o mapa escreve em «Candidato
   eleito», nunca uma dedução dos votos; a leitura falha se ele não tiver mais de metade dos votos. Vai para
   `cargo_publicado`, com o órgão `PR`, o cargo `presidente-da-republica` e o território `TOTAL`.
   A primeira volta de 2026 não elegeu ninguém e não tem linha.
4. **O território destas linhas é `TOTAL`**, o território nacional e o estrangeiro. Fica ao lado da linha
   do país, que o SGMAI dá, e as duas nunca se somam.
5. **Os nomes dos candidatos.** O mapa escreve o nome completo, o SGMAI um nome curto. A opção fica com o
   nome curto e guarda o completo em `denominacao`. A ligação exige que cada palavra do nome curto esteja
   no completo, pela mesma ordem, e que cada candidato tenha um par e um só; se não, a construção falha.
6. **Retificações.** As declarações sobre os mapas das legislativas de 2009 e 2011 (o nome de um
   deputado) e das europeias de 2014 (o número de votantes) são aplicadas ao mapa, que é a mesma fonte
   com dois ficheiros. A linha corrigida indica os dois. A leitura falha se o mapa não tiver o valor
   que a declaração manda corrigir. Nas presidenciais de 2011 a assembleia de apuramento corrigiu todos os
   números e a CNE publicou o mapa de novo: é esse que está carregado, e não o primeiro. A declaração
   de 2005 só traz resultados de Évora, em imagem: não é lida.
7. **Siglas.** Ficam as impressas. O mapa de 2024 das europeias não as imprime: cada lista recebe a que
   as folhas do mesmo ato lhe dão, numa tabela fechada do leitor, e um nome que lá não esteja faz falhar.
8. **Conferência da leitura.** Votos contra percentagens impressas, votos das listas contra o total
   válido, mandatos contra o número de lugares do ato, nomes contra o número que cada lista ou círculo
   declara. As percentagens não são carregadas. Na página da ata, cada linha e cada coluna têm de
   somar o que está impresso; se uma não somar, a leitura falha.
9. **Verificações.** `deputados-mandatos` (aviso) compara os deputados com os mandatos da linha do país
   quando o ato não tem linha `TOTAL`. `cargo-publicado` passa a aceitar o Presidente da República.
   Os relatórios não repetem nomes de candidatos: onde a opção é um nome, dizem «(candidato)».

## Consequências

- Entram 1 775 deputados (1 610 à Assembleia da República e 165 ao Parlamento Europeu), sete
  Presidentes eleitos, catorze totais definitivos e os votos definitivos de seis europeias por distrito,
  região e estrangeiro.
- Os totais definitivos diferem dos provisórios. Em 1996 e 2001 o mapa conta menos votantes do
  que a folha do SGMAI só para o país. Os dois valores ficam lado a lado, no relatório de cada ato.
- O mapa de 2016 conta 30 votantes cujo voto não se conseguiu apurar, e di-lo em nota: a soma dos votos
  fica 30 abaixo dos votantes, com aviso.
- Em 2011 o mapa escreve «BE» e o quadro «B.E.»; em 1999 a relação das europeias escreve «PCP/PEV» e o
  mapa «PCP-PEV». Ficam como estão, com aviso.
- O voto no estrangeiro das europeias de 1999 e 2004 passa a ter uma linha, que as folhas do SGMAI não
  dão. Continua a não haver votos por país ou consulado nas presidenciais até 2006 e nas europeias até 2004.
- Os ficheiros sem texto são o objeto do estudo sobre digitalizações
  ([ADR 0030](0030-estudo-das-digitalizacoes.md)).
