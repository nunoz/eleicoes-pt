# Dados pessoais

Este documento descreve que dados pessoais o projeto trata, com que fundamento, e como exercer
direitos. A decisão de fundo está no [ADR 0006](adr/0006-dados-pessoais.md).

> **Estado:** a versão 0.2.0 dos dados e o sítio publicado (<https://nunoz.github.io/eleicoes-pt/>)
> têm só resultados. Os únicos nomes de pessoas que contêm são os dos candidatos à Presidência da
> República, que são as opções de voto desses atos. As listas de candidatos não estão publicadas,
> nem nos dados nem no sítio: os pontos assinalados com «por definir» têm de estar preenchidos pelo
> responsável antes disso.

## Que dados

Nomes de candidatos e de eleitos em atos eleitorais portugueses, tal como publicados por fontes
oficiais (Comissão Nacional de Eleições, Secretaria-Geral do Ministério da Administração Interna,
Diário da República), acompanhados de:

- ato eleitoral, órgão e território ou círculo;
- lista ou candidatura por que concorreu;
- posição na lista e qualidade de efetivo ou suplente, quando a fonte as publica;
- indicação de ter sido eleito.

O projeto **não** publica número de identificação, morada, filiação, idade, naturalidade, profissão,
fotografia nem contactos, mesmo quando constem do documento de origem. Não acrescenta dados de
outras origens.

A candidatura por uma lista partidária revela uma opinião política, que é uma categoria especial de
dados.

## Fundamento

- Interesse legítimo na transparência e no estudo da vida democrática — artigo 6.º, n.º 1, alínea f),
  do Regulamento Geral sobre a Proteção de Dados.
- Dados manifestamente tornados públicos pelo próprio titular ao candidatar-se a um cargo público —
  artigo 9.º, n.º 2, alínea e).
- Reutilização de informação do setor público nos termos da Lei n.º 26/2016, que não dispensa o
  cumprimento das regras de proteção de dados.

## Ligação da mesma pessoa entre atos

O projeto pode indicar que duas candidaturas pertencem à mesma pessoa. Essa ligação:

- só é feita com indícios fortes e nunca apenas pelo nome: o mesmo nome completo, no mesmo
  concelho ou círculo, numa lista com um partido em comum e em atos a não mais de doze anos
  ([ADR 0011](adr/0011-candidaturas-e-pessoas.md));
- regista o método e o grau de confiança;
- não é feita quando o mesmo nome pertence a duas pessoas no mesmo lugar e ato;
- pode ser corrigida ou desfeita a pedido.

## Como um pedido de remoção é aplicado

O nome passa a constar de uma lista de supressão, guardada fora do repositório público. Todas as
construções dos dados retiram as candidaturas com esse nome, nos atos indicados ou em todos, e
registam apenas quantas linhas foram retiradas por fonte. Os ficheiros das versões já publicadas
que contenham o nome são substituídos.

## Medidas de contenção

- As páginas de pessoas (a pesquisa de candidatos e as listas e eleitos por território) pedem aos
  motores de busca que não as indexem; nenhuma outra página mostra os nomes das listas de candidatos.
- Os ficheiros de origem não são redistribuídos.
- O site não usa cookies, não tem analítica e não carrega conteúdo de terceiros.
- Os pedidos de remoção são guardados fora do repositório público.

## Exercer direitos

Qualquer pessoa pode pedir acesso, retificação, oposição ao tratamento ou apagamento dos seus dados.

- **Responsável pelo tratamento:** por definir antes da publicação das listas de candidatos.
- **Contacto privado:** por definir antes da publicação das listas de candidatos. Não faça estes pedidos em registos públicos
  do GitHub.
- **Prazo de resposta:** um mês a contar da receção do pedido.
- **O que acontece:** um erro confirmado pela fonte oficial é corrigido; uma ligação entre atos
  contestada é desfeita; um pedido de oposição é avaliado caso a caso, pesando o interesse público
  na informação (maior para eleitos e para atos recentes) e a situação de quem pede.

Pode também apresentar reclamação à Comissão Nacional de Proteção de Dados: <https://www.cnpd.pt>.

## Antes da publicação das listas de candidatos

Passos que cabem ao responsável e que ainda não foram dados:

1. indicar a identidade e o contacto privado acima;
2. fazer a avaliação de impacto e o teste de ponderação do interesse legítimo;
3. obter a Deliberação n.º 660/2011 da CNPD, sobre a publicação de candidatos não eleitos;
4. decidir, com apoio jurídico, se os candidatos não eleitos e a ligação entre atos são publicados.
