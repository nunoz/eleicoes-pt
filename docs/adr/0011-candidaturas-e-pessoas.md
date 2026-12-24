# 0011 — Listas de candidatos e ligação de pessoas entre atos

Estado: aceite (2026-12-24). Acrescenta ao [ADR 0002](0002-modelo-de-dados.md), ao
[ADR 0004](0004-fontes-e-proveniencia.md) e ao [ADR 0006](0006-dados-pessoais.md); não substitui
nenhum.

## Contexto

Até aqui os únicos nomes no conjunto de dados eram os dos eleitos dos mapas oficiais da CNE
(autárquicas de 2013 a 2025). Os sítios de resultados do SGMAI publicam, em JSON estático, as listas
de candidatos de quinze atos entre 2015 e 2025, em três formatos, e em alguns dizem quem foi eleito.
O ADR 0006 fixou os campos publicáveis e as regras de ligação entre atos, mas não como se carregam
listas feitas de dezenas de ficheiros, nem as regras concretas da ligação.

## Decisão

### Candidaturas

1. **Uma fonte pode ser feita de vários ficheiros.** As listas de um sítio (um pedido por círculo e
   por página) são **uma** fonte do ato, `<ato>/sgmai-candidatos`. A linha de `fonte` dá o endereço
   do sítio, a pasta dos ficheiros, a soma dos bytes e a consulta mais recente, sem `sha256`; a
   tabela nova **`fonte_ficheiro`** (`fonte_id`, `ficheiro`, `url`, `consultado`, `bytes`,
   `sha256`) lista cada ficheiro de cada fonte, também das que têm um só.
2. **`candidatura` ganha `efetivo`** (verdadeiro, falso, ou vazio quando a fonte não o diz, como
   nos mapas de eleitos da CNE) e o identificador passa a nomear a fonte:
   `<fonte_id>/<órgão>/<território>/<chave da lista ou ->/<E|S|vazio><ordem>`. A mesma pessoa na
   mesma lista dada por duas fontes são duas linhas, lado a lado, como nos resultados.
3. **`eleito` só é preenchido quando a fonte o diz.** Verdadeiro ou falso nos territórios em que o
   sítio dá uma resposta própria com os eleitos e o número de nomes confere com os mandatos que o
   próprio sítio dá às listas; vazio nos restantes, com nota. Nos sítios das autárquicas, que só
   dão o primeiro nome de cada lista à câmara, é eleito o da lista que o sítio marca como tendo o
   presidente; dos outros nada se diz. Nunca se deduz um eleito da ordem na lista e dos mandatos.
4. **O território da lista é o do ato.** Os códigos do sítio resolvem-se como os das folhas do
   SGMAI; o sítio de 2025, sem códigos, liga-se pelo nome do concelho dentro do distrito ou da
   região. Um círculo ou continente tem de estar definido pelos resultados do ato: uma lista num
   território que o ato não tem falha a construção.
5. **A data do sítio é conferida** quando ele a publica (formato de 2021 em diante). Uma diferença
   até sete dias é aceite com nota (o sítio das europeias de 2024 dá a data do início do voto
   antecipado); maior do que isso falha. Os sítios antigos não dão data: fica nota.
6. **Verificações novas:** `eleitos-candidatos` (eleitos nomeados por lista contra os mandatos do
   resultado canónico, só onde a fonte diz de todos se foram eleitos), `candidatos-sem-lista`
   (nomes numa lista que não tem resultados no território) e `listas-sem-candidatos` (informação).

### Pessoas

7. **A ligação é um passo próprio**, `eleicoes-pt link`, que lê as candidaturas de todos os atos
   construídos e escreve `pessoa` e `pessoa_ligacao` em `data/processed/_pessoas/`. Cada
   candidatura tem exatamente uma linha em `pessoa_ligacao`; a maioria fica sozinha
   (`sem-ligacao`).
8. **Regras**, cada uma um `metodo` com a sua `confianca`:

   | Método | Confiança | Liga |
   |---|---|---|
   | `mesma-candidatura` | alta | duas fontes que dão o mesmo nome na mesma lista, órgão e território do mesmo ato |
   | `mesmo-ato-e-lista` | média | no mesmo ato, o mesmo nome completo em dois órgãos do mesmo concelho, em listas com um partido em comum; numa ilha e no círculo de compensação, na mesma lista; ou na mesma lista escrita de duas formas por duas fontes |
   | `mesmo-territorio-e-lista` | média | em dois atos a não mais de doze anos, o mesmo nome completo no mesmo lugar (o concelho nos órgãos locais, o círculo nos outros), em listas com um partido em comum |
   | `manual` | revista | par revisto em `data/overrides/pessoas.yaml` |

9. **Nunca só pelo nome.** Nome completo é o que tem pelo menos três palavras, sem contar
   partículas («de», «da», «dos», «e»); compara-se sem acentos, maiúsculas ou pontuação. Um rótulo
   que qualquer lista pode usar («IND», «INDEPENDENTES») não conta como partido em comum, e uma
   linha sem lista nunca se liga a outra. O lugar compara-se por identificador **e** nome. Listas
   nacionais (Parlamento Europeu) não têm lugar que sirva de contexto: só se ligam dentro do ato.
10. **Na dúvida não se liga.** Um nome que aparece duas vezes onde uma pessoa só pode estar uma
    (duas vezes na mesma lista, em duas listas do mesmo órgão, em duas freguesias do mesmo
    concelho) é de duas pessoas nesse lugar: aí nada se infere, em nenhum ato. Entre atos, cada
    pessoa liga-se ao ato anterior mais próximo em que o nome tem lista com partido em comum; se
    servirem duas pessoas, ou uma servir a duas, não se liga.
11. **Revisões manuais** são pares de identificadores de candidatura com motivo e evidência:
    `ligar` junta, `separar` retira uma ligação das regras; o motivo e a evidência não levam
    nomes de pessoas. Um par que nomeia uma candidatura
    inexistente, que as regras já ligam, que já não é preciso ou que não separa de facto falha o
    passo (neste último caso com o caminho que ainda une as duas linhas).
12. **`pessoa_id` é derivado** da primeira candidatura da pessoa e **pode mudar entre versões** do
    conjunto de dados quando entram atos novos. Não é um identificador estável de ninguém.
13. **Supressão.** `data/overrides/supressao.yaml` (fora do Git) lista nomes, em todos os atos ou
    só em alguns. A construção retira a linha inteira de cada candidatura com esse nome, de
    qualquer homónimo incluído, e regista em `fonte_nota` quantas retirou por fonte. Cada
    construção diz no registo quando a lista não existe, apaga as tabelas de pessoas (que deixam
    de corresponder ao ato) e o passo de ligação recusa atos construídos antes de a lista mudar.
    Uma versão publicada exige a lista presente, ainda que vazia (Fase 5).
14. **Nenhum nome é escrito** em mensagens de erro, registos ou relatórios de qualidade: só
    contagens e identificadores de candidatura.

## Consequências

- Ficam carregadas as listas das legislativas de 2015 a 2025, das europeias de 2019 e 2024, das
  regionais da Madeira de 2019 a 2025 e dos Açores de 2024, e os cabeças de lista às câmaras de
  2017, 2021 e 2025. Sem nomes de eleitos: legislativas de 2015 e 2019 e Madeira de 2019.
- Os órgãos locais dependem de fontes diferentes para candidatos (só o primeiro de cada lista à
  câmara) e eleitos (mapa da CNE): a ligação `mesma-candidatura` junta as duas linhas.
- A ligação entre atos cobre menos casos do que um emparelhamento por nome: quem muda de concelho,
  de círculo ou para uma lista sem partido em comum não é ligado, e os homónimos no mesmo lugar e
  ato bloqueiam a inferência. É o custo aceite no ADR 0006.
- A supressão retira também homónimos do mesmo nome nos atos abrangidos, e o total de eleitos
  nomeados deixa de conferir com os mandatos nessa lista (aviso explicado pela nota).
- `pessoa` e `pessoa_ligacao` só existem depois de `eleicoes-pt link`; a publicação dessas tabelas
  e das páginas de pessoa continua dependente das decisões que o ADR 0006 deixa ao responsável.

## Alternativas consideradas

- **Um ficheiro, uma fonte:** 261 fontes para quinze atos, e a mesma lista partida por páginas;
  rejeitada.
- **Deduzir os eleitos da ordem e dos mandatos:** dá o resultado certo na maioria dos casos, mas é
  um valor que a fonte não publica e falha com renúncias e substituições; rejeitada.
- **Ligar por nome e data de nascimento ou outro identificador:** as fontes não os publicam e o
  ADR 0006 proíbe enriquecer; rejeitada.
- **Ligar entre círculos ou concelhos diferentes pelo nome e pelo partido:** aumenta a cobertura à
  custa de juntar homónimos; rejeitada.
- **Guardar o nome vazio numa candidatura suprimida:** a posição na lista continua a apontar para
  o titular; rejeitada em favor de retirar a linha.
