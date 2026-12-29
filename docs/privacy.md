# Dados pessoais

Este documento descreve que dados pessoais o projeto trata, com que fundamento, e como exercer
direitos. A decisão de fundo está no [ADR 0006](adr/0006-dados-pessoais.md).

> **Estado:** desde 2026-12-25, por decisão do responsável
> ([ADR 0020](adr/0020-publicacao-das-listas-de-candidatos.md)), o sítio publicado
> (<https://nunoz.github.io/eleicoes-pt/>) mostra as listas de candidatos e de eleitos, e as versões
> dos dados, da 0.3.0 em diante, têm um arquivo de candidaturas ao lado do arquivo de resultados. As versões 0.1.0
> e 0.2.0 têm só resultados. Desde 2026-12-28 há também nomes no próprio repositório, em
> `data/transcricoes/`: os dos candidatos às presidenciais de 1976 a 1991 e os dos deputados eleitos de 1976 a 1995.

## Que dados

Nomes de candidatos e de eleitos em atos eleitorais portugueses, tal como publicados por fontes
oficiais (Comissão Nacional de Eleições, Secretaria-Geral do Ministério da Administração Interna,
Diário da República), acompanhados de:

- ato eleitoral, órgão e território ou círculo;
- lista ou candidatura por que concorreu;
- posição na lista e qualidade de efetivo ou suplente, quando a fonte as publica;
- indicação de ter sido eleito;
- nas autárquicas de 2005 a 2025, o cargo de presidente da câmara ou de presidente da junta, como
  **campo derivado pelo projeto**: o primeiro eleito da lista mais votada, segundo a Lei n.º 169/99.
  É uma leitura do projeto e não um dado de uma fonte; é sempre mostrado à parte e não diz quem tomou posse
  ([ADR 0021](adr/0021-presidentes-como-campo-derivado.md));
- nas autárquicas de 1976 a 2005, o nome, o concelho e a lista de quem a CNE publica como presidente
  da câmara eleito ([ADR 0027](adr/0027-presidentes-de-camara-publicados-pela-cne.md)). Estes nomes não
  são ligados a outras candidaturas; um pedido de remoção indica o nome tal como a CNE o escreve;
- nas presidenciais de 1976 a 2026, o candidato que o mapa oficial dá como eleito
  ([ADR 0029](adr/0029-mapas-nacionais-da-cne.md), [ADR 0031](adr/0031-totais-transcritos-das-presidenciais.md)). Os candidatos a Presidente da República são as
  próprias opções de voto e fazem parte dos resultados. Os de 1976 a 1991 estão também no repositório, em
  `data/transcricoes/`: um pedido de remoção aceite obriga a retirá-los daí à mão;
- nas legislativas de 1976 a 1995, os deputados eleitos, transcritos pelo projeto da imagem do mapa oficial e
  marcados como transcrição ([ADR 0032](adr/0032-deputados-transcritos-dos-mapas.md)). Estão também em
  `data/transcricoes/`, com a mesma obrigação. A leitura foi feita com dois programas de reconhecimento de texto
  e um assistente de inteligência artificial, e nenhuma pessoa reviu o conjunto: quem encontrar um nome errado
  pode pedir a retificação.

O nome é publicado como a fonte o escreve e também com as maiúsculas normalizadas, que é a forma que o sítio
mostra ([ADR 0034](adr/0034-nomes-apresentados.md)). É o mesmo nome: um pedido de remoção retira as duas formas.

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
construções dos dados retiram as candidaturas e os cargos publicados com esse nome, nos atos
indicados ou em todos, e registam apenas quantas linhas foram retiradas por fonte. Os ficheiros das versões já publicadas
que contenham o nome são substituídos.

Se o nome estiver em `data/transcricoes/`, é também retirado daí à mão, em todas as formas em que lá esteja (a
impressa e a retificada): nos deputados, a entrada passa a `{pagina: N, retirado: true}`. Isto não apaga as
versões anteriores do ficheiro no histórico do Git, nem os arquivos de código que o GitHub junta a cada versão
publicada, nem as cópias que terceiros tenham feito. Reescrever o histórico é uma decisão à parte, que não chega
às cópias de terceiros.

A lista de supressão atua sobre as candidaturas e sobre os cargos publicados pela CNE (presidentes
de câmara e Presidente da República). Duas fontes podem escrever de forma diferente o nome da mesma
pessoa, como acontece com alguns presidentes de câmara de 2005 e alguns deputados de 1976 a 1995, de 2005, de 2015 e
de 2019: o pedido leva todas as grafias. O arquivo com nomes não se escreve enquanto uma tabela tiver um nome da lista. A denominação oficial de algumas listas de cidadãos
inclui o nome de quem as encabeça; faz parte do resultado publicado pela CNE e não é retirada por
essa via. O mesmo vale para os candidatos a Presidente da República, cujos nomes são as opções de voto.

## Medidas de contenção

- As páginas de pessoas (a pesquisa de candidatos e as listas e eleitos por território) pedem aos
  motores de busca que não as indexem; nenhuma outra página mostra os nomes das listas de candidatos.
  Os ficheiros de dados que essas páginas leem não podem levar esse pedido, e o alojamento do sítio
  não permite outro: um motor de busca pode indexá-los.
- Os ficheiros de `data/transcricoes/` são texto num repositório público: os motores de busca podem indexá-los,
  e o projeto não tem forma de o impedir.
- Os ficheiros de origem não são redistribuídos.
- O site não usa cookies, não tem analítica e não carrega conteúdo de terceiros. Se o leitor escolher
  um tema (claro ou escuro), essa escolha fica guardada só no seu navegador e nunca é enviada.
- A lista dos nomes retirados a pedido é guardada fora do repositório público. A comparação é pelo nome
  tal como foi lido: se a fonte o traz com palavras coladas ou partidas (há uma nota da fonte nesses
  atos), a lista tem de ter também essa forma.

## Exercer direitos

Qualquer pessoa pode pedir acesso, retificação, oposição ao tratamento ou apagamento dos seus dados.

- **Responsável pelo tratamento:** o dono deste repositório no GitHub, conta
  [`nunoz`](https://github.com/nunoz).
- **Contacto em privado:** o relato privado do GitHub,
  <https://github.com/nunoz/eleicoes-pt/security/advisories/new>, que só o dono do repositório lê.
  Diga no título que é um pedido sobre dados pessoais. Exige conta no GitHub.
- **Contacto público:** um [registo no repositório](https://github.com/nunoz/eleicoes-pt/issues).
  Fica à vista de todos: não escreva nele mais dados pessoais do que os precisos para identificar a
  candidatura (ato, órgão, território e lista chegam quase sempre).
- **Prazo de resposta:** um mês a contar da receção do pedido.
- **O que acontece:** um erro confirmado pela fonte oficial é corrigido; uma ligação entre atos
  contestada é desfeita; um pedido de oposição é avaliado caso a caso, pesando o interesse público
  na informação (maior para eleitos e para atos recentes) e a situação de quem pede.

Pode também apresentar reclamação à Comissão Nacional de Proteção de Dados: <https://www.cnpd.pt>.

## A decisão de publicar

O [ADR 0006](adr/0006-dados-pessoais.md) punha quatro condições à publicação das listas. Em
2026-12-25 o responsável decidiu publicá-las
([ADR 0020](adr/0020-publicacao-das-listas-de-candidatos.md)): as pessoas que nelas constam
candidataram-se a eleições livres, e a lei eleitoral obriga à publicidade das listas. O estado de
cada condição:

1. identidade e contacto do responsável: indicados acima;
2. avaliação de impacto e teste de ponderação do interesse legítimo: **não foram escritos**;
3. Deliberação n.º 660/2011 da CNPD, sobre a publicação de candidatos não eleitos: **não foi
   obtida**;
4. candidatos não eleitos e ligação entre atos: o responsável decidiu publicá-los; o projeto não
   tem registo de parecer jurídico sobre essa decisão.
