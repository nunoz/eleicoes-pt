# 0032 — Deputados de 1976 a 1995, transcritos dos mapas oficiais

Estado: aceite (2026-12-28, por decisão do responsável do projeto, que autorizou a transcrição destes nomes e
fixou o método). Altera, para os ficheiros de `data/transcricoes/`, a regra do
[ADR 0006](0006-dados-pessoais.md) de não versionar nenhum nome real. Executa o ponto 2 da decisão do [ADR 0030](0030-estudo-das-digitalizacoes.md) para os
deputados e estende o [ADR 0031](0031-totais-transcritos-das-presidenciais.md).

## Contexto

Os mapas oficiais das oito legislativas de 1976 a 1995 são imagens do Diário da República, sem texto. São a
única publicação oficial que diz quem foi eleito, por círculo e por lista: 1 973 lugares.

## Decisão

1. **Os nomes são transcritos** para `data/transcricoes/ar-<data>.yaml`, um ficheiro por ato, versionado e
   preso ao `sha256` da imagem lida. Os resultados continuam a vir do quadro da CNE.
2. **É uma fonte própria**, `cne-mapa-transcrito`. Cada nome traz o ficheiro e a página do PDF em `fonte_local`, e o
   sítio diz ao lado de cada um «transcrito» e a página, na lista do círculo e na página da pessoa.
3. **O nome fica como o mapa o imprime**, gralhas incluídas. Só muda onde uma declaração publicada no Diário da
   República o corrige; o ficheiro guarda as duas formas e a linha indica os dois documentos.
4. **O que ficou em dúvida não é carregado.** O ficheiro guarda o lugar e o motivo, sem o nome, e a ordem dos
   outros eleitos não se altera.
5. **A construção falha** se os nomes e as dúvidas de uma lista não forem tantos quantos o mapa imprime, ou se as
   listas não somarem o número do círculo e os círculos o total da Assembleia.
6. A sigla é a do quadro de resultados do mesmo mapa. Em 1991 a relação escreve CDU e o quadro PCP/PEV.

## Como se leu e conferiu

**Três leituras.** Tesseract, Vision (macOS) e a leitura da imagem ampliada por um assistente de inteligência
artificial (Claude). As três coincidem em 1 907 dos 1 973 nomes. As 66 linhas em que não coincidem e mais três
que a leitura da imagem marcara como duvidosas foram vistas de novo, ampliadas: três ficaram em dúvida.

**Contagens.** Cada lista e cada círculo tem o número de nomes que o mapa imprime, e os mandatos do quadro da CNE em todos
os círculos menos um: em 1983, Fora da Europa, o quadro dá três mandatos e o mapa dois.

**Outros atos.** Compararam-se os nomes com os 186 676 já carregados: 92 palavras não existem neles, seis
diferem só num acento, e há cerca de 45 pares de nomes quase iguais entre atos. Vistos na imagem, estão impressos assim.

**Dados abertos da Assembleia da República.** A «Informação de Base» das legislaturas I a VII tem os nomes completos
dos deputados. Serviu só para confrontar: nenhum valor foi copiado e os ficheiros não fazem parte dos dados.

| ato | igual | só acentos ou maiúsculas | só partículas | outra diferença |
|---|---|---|---|---|
| 1976 | 193 | 13 | 28 | 29 |
| 1979 | 191 | 10 | 22 | 27 |
| 1980 | 188 | 14 | 23 | 25 |
| 1983 | 182 | 22 | 24 | 22 |
| 1985 | 182 | 25 | 34 | 9 |
| 1987 | 168 | 32 | 32 | 18 |
| 1991 | 134 | 39 | 37 | 20 |
| 1995 | 125 | 33 | 53 | 19 |

As diferenças de uma letra ou de uma palavra (32 linhas) foram vistas outra vez na imagem: estão todas no mapa. As restantes
são nomes que uma das fontes escreve mais completos ou pessoas que a outra não tem.

**Retificações.** A CNE publica três declarações que corrigem estes mapas. A de 16 de outubro de 1976 corrige três
nomes e a n.º 2/96 outros dois. Quatro foram aplicadas. A quinta (1976, Lisboa) cita o nome com um apelido que
não é o que o mapa imprime, pelo que não se sabe se também o corrige: ficou em dúvida. A n.º 6/95 só corrige o quadro de
resultados, que vem da folha da CNE.

**Taxa de erro.** Conferiram-se com a imagem 300 nomes tirados ao acaso dos 1 970 lidos: **nenhum erro em 300**, o que
põe a taxa abaixo de cerca de 1 %, com 95 % de confiança. A conferência foi feita pelo mesmo assistente e com a
transcrição à vista; não substitui a de uma pessoa, que ninguém fez para o conjunto dos nomes.

## Resultado

| ato | lugares | carregados | em dúvida |
|---|---|---|---|
| 1976 | 263 | 261 | 2 |
| 1979 | 250 | 250 | 0 |
| 1980 | 250 | 250 | 0 |
| 1983 | 250 | 249 | 1 |
| 1985 | 250 | 249 | 1 |
| 1987 | 250 | 250 | 0 |
| 1991 | 230 | 230 | 0 |
| 1995 | 230 | 230 | 0 |
| **total** | **1 973** | **1 969** | **4** |

## Consequências

- Há deputados eleitos nomeados em todas as legislativas. Fica por ler a Constituinte de 1975.
- Os nomes passam a estar também no repositório, e não só nos dados publicados. Um pedido de remoção aceite obriga a
  retirá-los daí à mão: a entrada passa a `{pagina: N, retirado: true}`, sem o nome impresso, o retificado nem o motivo
  ([privacy.md](../privacy.md)). O histórico do Git e as cópias já feitas mantêm as versões anteriores.
- A ligação entre atos segue as regras do [ADR 0011](0011-candidaturas-e-pessoas.md), sem exceções. Como o mapa varia a grafia
  de uma pessoa de um ato para outro, há ligações que não se fazem.
