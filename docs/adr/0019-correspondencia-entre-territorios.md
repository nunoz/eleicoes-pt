# 0019 — Correspondência entre territórios e histórico por freguesia

Estado: aceite (2026-12-25). Concretiza a tabela `territorio_correspondencia` prevista no
[ADR 0002](0002-modelo-de-dados.md) e adiada pelo [ADR 0008](0008-territorio-ao-longo-do-tempo.md),
e muda a forma como o sítio guarda o histórico de um território
([ADR 0015](0015-consulta-com-filtros-no-navegador.md)). Não substitui nenhum.

## Contexto

Cada ato usa a lista de territórios do INE em vigor na sua data (ADR 0008). Um código não significa
o mesmo sítio em todas as listas: as ilhas dos Açores foram recodificadas entre 1991 e 2001, a
reorganização de 2013 agregou 4 260 freguesias em 3 092 e a revisão de 2025 extinguiu 135 uniões e
repôs 302 freguesias, com códigos novos. O sítio mostrava a evolução entre atos só do concelho para
cima, juntando os atos pelo identificador do território — o que partia em dois o histórico dos
concelhos e ilhas dos Açores — e não a mostrava para as freguesias.

O INE publica o que liga as listas, em quatro documentos, todos já referidos em
[`sources.md`](../sources.md):

- a comparação das listas de 1960 a 2021, em que cada linha alinha o mesmo território nas várias
  datas;
- a correspondência da reorganização de 2013: uma linha por freguesia antiga e freguesia nova que a
  contém, no todo ou em parte;
- as duas correspondências de 2025: das uniões extintas para as freguesias novas, e das freguesias
  anteriores a 2013 para as freguesias repostas.

## Decisão

1. **Tabela `territorio_correspondencia`**, uma só para o conjunto de dados, em
   `data/processed/_territorio/`, construída por `just territorios`. Cada linha liga um território
   de uma lista (`de_data`, `de_id`) a um território de uma lista posterior (`para_data`,
   `para_id`), com os nomes tal como o documento os escreve, o nível, a relação, se só uma parte
   passou (`parcial`), o ano da reorganização quando o documento o diz (`ano`) e a proveniência
   (`fonte`, `fonte_local`). As listas anteriores a 1981 ficam de fora: nenhum ato as usa.
2. **Relações**, lidas dos documentos e nunca deduzidas de um nome:

   | Relação | Quando |
   |---|---|
   | `igual` | o mesmo território, com o mesmo código e o mesmo nome |
   | `renomeado` | o mesmo território e código, com outro nome |
   | `recodificado` | o mesmo território, com outro código |
   | `agregado_em` | o território antigo passou, com outros, para o novo |
   | `desagregado_em` | o novo saiu de um antigo que deu lugar a vários, ou que acabou |
   | `reposto_em` | freguesia anterior a 2013 que o INE dá como reposta em 2025 |

   As quatro primeiras e a última dizem que os dois extremos são **o mesmo território**. Na
   correspondência de 2013 a relação sai das contagens do próprio documento: uma freguesia antiga
   com uma só nova, que só a tem a ela, é o mesmo território; várias antigas na mesma nova são
   agregações; uma antiga em várias novas é uma desagregação. O sufixo «(parte)» do documento passa
   para `parcial` e não fica no nome. O ADR 0002 previa `desagregado_de` e `transferido`: a
   primeira passa a `desagregado_em`, para que todas as relações se leiam do território antigo para
   o novo, e a segunda não é precisa, porque os documentos não a distinguem de uma recodificação.
3. **Qual documento vale em 2013.** Para as freguesias entre as listas de 2011 e de 2021 vale a
   correspondência de 2013 e não o alinhamento da lista de comparação, porque é o documento da
   própria reorganização. Os dois divergem em doze casos, contados em
   [`quality/correspondencia.md`](../quality/correspondencia.md): duas linhas que a lista alinha
   com outra freguesia e dez correspondências de um para um que a lista não alinha. Acima da
   freguesia vale a lista de comparação.
4. **O que não mudou em 2025.** As correspondências de 2025 só nomeiam o que mudou. Um território
   que elas não nomeiam e que tem o mesmo código e o mesmo nome nas listas de 2021 e de 2025 é o
   mesmo território. É a única ligação que não vem escrita numa linha de um documento, e é limitada
   por uma verificação: as freguesias de 2025 têm de ser exatamente as mantidas mais as novas.
5. **Verificações.** A construção falha se um documento não bater com as listas de que fala:
   códigos antigos de 2013 diferentes das freguesias de 2011, códigos novos diferentes das de 2021,
   as duas correspondências de 2025 com freguesias novas diferentes, códigos repostos que não
   existiam em 2011, uma ligação dita duas vezes, ou dois territórios da mesma lista na mesma
   linhagem.
6. **Linhagem.** Os territórios ligados por relações de «o mesmo território» formam uma linhagem.
   A sua chave é o identificador que tem na última lista em que existe; quando dois territórios
   diferentes acabam com o mesmo identificador, o que não chega à lista mais recente leva o ano da
   sua última lista (`110633-2011`: Santa Maria dos Olivais até 2011; `110633`: Olivais desde
   2013). Uma freguesia reposta em 2025 é a mesma linhagem da freguesia anterior a 2013; a união em
   que esteve entre uma e outra é outro território.
7. **No sítio**, o histórico é guardado por linhagem, em todos os níveis das listas do INE. Cada
   documento de histórico diz os códigos que o território teve e as linhagens a que está ligado
   (agregações e separações), com ligação para o histórico de cada uma. **Os resultados de
   territórios diferentes nunca são somados nem repartidos**: a série de uma união começa em 2013 e
   a de cada freguesia agregada acaba em 2011. Um território de uma lista que nenhum documento liga
   a outra lista (sete freguesias) tem histórico só nos atos dessa lista. Os territórios que só uma
   fonte define (consulados, países, freguesias que nenhuma lista do INE tem) continuam sem
   histórico: nada oficial os liga entre atos.
8. A tabela vai no arquivo de resultados de cada versão dos dados, e a página de fontes do sítio
   lista os cinco documentos do INE de que sai.

## Consequências

- O histórico passa de 377 para 5 529 territórios e o sítio de 78 MB para 154 MB.
- O histórico dos concelhos e ilhas dos Açores deixa de estar partido pela recodificação.
- Uma freguesia de um ato que o construtor foi buscar à lista de outra data (ADR 0008) segue a
  linhagem dessa lista: a data fica no fim de `fonte_local` da tabela `territorio`.
- Quem compara freguesias entre atos tem de passar por esta tabela, como o ADR 0002 já dizia.
- Fica por fazer a comparação lado a lado de uma união com a soma das freguesias que a formaram:
  seria um valor calculado pelo projeto, que nenhuma fonte publica.
