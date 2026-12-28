# 0027 — Presidentes de câmara que a CNE publica, de 1976 a 2005

Estado: aceite (2026-12-28). Acrescenta um campo à lista de dados pessoais do
[ADR 0006](0006-dados-pessoais.md) e completa o [ADR 0021](0021-presidentes-como-campo-derivado.md),
que só dá presidentes onde há um mapa oficial com votos e eleitos.

## Contexto

A CNE tem, para cada eleição autárquica de 1976 a 2005, um ficheiro com a «Relação dos Eleitos para
Presidente da Câmara Municipal»: por distrito ou região autónoma, o concelho, o nome e a sigla da
lista. São nove PDF com texto, de seis a dez páginas.

A relação dá um cargo e mais nada. Não dá votos, nem a posição na lista, nem os outros eleitos, nem
códigos de concelho. De 1976 a 2001 é a única fonte carregada com nomes de eleitos locais.

## Decisão

1. **Tabela própria, `cargo_publicado`**: `ato_id`, `orgao`, `territorio_id`, `cargo`
   (`presidente-da-camara`), `nome`, `sigla_chave`, `sigla`, `denominacao`, `fonte_id` e
   `fonte_local`. É uma tabela de factos de fonte. Não entra em `candidatura`, porque a fonte não diz
   a posição na lista, nem em `cargo_derivado`, que é uma leitura do projeto.
2. **O nome e a sigla ficam como estão impressos**, incluindo as abreviaturas e a gralha «PPD/PDS»
   de 2005. Em 2001 a relação marca três grupos de cidadãos com `I *` e dá o nome de cada um em nota de
   rodapé: a sigla fica `I` e o nome da nota vai para `denominacao`. A marca «(IND)», que aparece a seguir a
   alguns nomes, não faz parte do nome: não é carregada, e uma nota da fonte diz quantas são.
3. **Os concelhos ligam-se pelo nome, dentro do distrito** ([ADR 0022](0022-eleitos-de-um-mapa-que-so-da-nomes.md)).
   Os que a relação escreve de outra forma («V. Nova Gaia», «Feira») têm uma correção em
   `data/overrides/`, com motivo e evidência.
4. **Não se liga à pessoa.** Os nomes não entram em `_pessoas` nem na pesquisa por nome: faltam a
   posição e o nome completo de que o [ADR 0011](0011-candidaturas-e-pessoas.md) precisa.
5. **Sem apuramento.** A relação não conta votos: não é apuramento provisório nem definitivo e não
   altera a precedência entre fontes ([ADR 0004](0004-fontes-e-proveniencia.md)).
6. **Dados pessoais.** Só o nome, o concelho, a lista e o cargo de quem foi eleito para um cargo
   público. A tabela vai apenas no arquivo das candidaturas, só aparece nas páginas do sítio que pedem
   para não ser indexadas, e a lista de supressão aplica-se-lhe na construção. Um pedido tem de indicar
   o nome tal como a relação o escreve, que pode estar abreviado.
7. **Verificações.** `cargo-publicado` (erro) exige um cargo de câmara municipal num concelho, e
   `chaves-unicas` um só por concelho e fonte. `presidente-por-publicar` (info) lista os concelhos em
   falta. `presidente-publicado-repetido` (aviso)
   lista os concelhos a que a mesma relação dá o mesmo nome. `presidente-publicado-lista` (aviso) compara a lista publicada com a mais votada, e
   `presidente-publicado-derivado` (aviso) compara, em 2005, o nome publicado com o derivado. Nenhuma
   mostra nomes de pessoas nem altera um valor.

## Consequências

- Há 2 750 presidentes de câmara publicados, um por cada concelho de cada um dos nove atos.
- Em 1976, de 1982 a 2001, a lista publicada é sempre a mais votada nas folhas do SGMAI, contadas em separado. Em 1979
  difere em dez concelhos: nada é corrigido e os casos estão no relatório do ato.
- Em 1979 a relação imprime o mesmo nome em dois concelhos, Alfândega da Fé e Vila Nova de Foz Côa. Fica
  como está, com aviso no relatório.
- Em 2005 o nome publicado concorda com o derivado em 306 dos 308 concelhos; os outros dois têm menos
  de duas palavras em comum e a mesma lista.
- A correção de um nome de concelho que a CNE venha a escrever como a lista passa a falhar a
  construção, como as outras.
