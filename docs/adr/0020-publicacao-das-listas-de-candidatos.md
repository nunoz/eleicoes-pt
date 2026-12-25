# 0020 — Publicação das listas de candidatos

Estado: aceite (2026-12-25). Substitui a secção «Antes de publicar o site» do
[ADR 0006](0006-dados-pessoais.md) e o ponto «Contacto» da sua decisão; altera a adenda do
[ADR 0005](0005-armazenamento-e-distribuicao.md) na parte em que a Release levava só os resultados.
O resto desses registos, e os [ADR 0011](0011-candidaturas-e-pessoas.md),
[0013](0013-sitio-estatico-em-python.md) e [0016](0016-listas-e-eleitos-por-territorio.md), mantêm-se.

Este registo descreve uma decisão do responsável pelo projeto. Não é aconselhamento jurídico.

## Contexto

O conjunto de dados tem, em quinze atos de 2015 a 2025 e nos mapas oficiais das autárquicas, os nomes
de candidatos e de eleitos que as fontes oficiais publicam, e a ligação da mesma pessoa entre atos
(ADR 0011). Até aqui estavam só em local: o sítio foi publicado sem listas e as versões 0.1.0 a 0.3.0
levaram só os resultados, porque o ADR 0006 punha quatro condições à publicação de nomes, todas a
cargo do responsável:

1. indicar a identidade e o contacto privado em `docs/privacy.md`;
2. escrever a avaliação de impacto e o teste de ponderação do interesse legítimo;
3. obter a Deliberação n.º 660/2011 da CNPD e o desfecho do pedido da CNE de 2011;
4. decidir, com apoio jurídico se possível, se os candidatos não eleitos e a ligação entre atos se
   mantêm.

## Decisão

Em 2026-12-25 o responsável decidiu publicar tudo: as listas de candidatos e de eleitos no sítio e o
arquivo de candidaturas na Release de dados. A razão que deu: quem consta das listas candidatou-se a
eleições livres num país democrático, e a lei eleitoral obriga à publicidade das listas de
candidatos.

1. **Responsável e contacto.** O responsável pelo tratamento é o dono do repositório no GitHub (a
   conta `nunoz`). Não há endereço de correio dedicado. O contacto em privado faz-se pelo relato
   privado do GitHub, que só o dono do repositório lê; quem aceitar que o pedido fique público pode
   abrir um registo no repositório. Fica sem efeito a regra «nunca issues públicas» do ADR 0006.
2. **Condições 2 e 3 dispensadas pelo responsável.** A avaliação de impacto e o teste de ponderação
   não foram escritos, e a Deliberação n.º 660/2011 não foi obtida. `docs/privacy.md` di-lo.
3. **Condição 4.** Os candidatos não eleitos e a ligação entre atos são publicados tal como o ADR 0006
   e o ADR 0011 os decidiram. O projeto não tem registo de parecer jurídico sobre esta decisão.
4. **Sítio.** `just site` passa a ser a construção publicada, com as páginas «Pesquisar candidatos» e
   «Listas e eleitos». Essas páginas continuam com `noindex, nofollow` e fora do mapa do sítio.
5. **Release.** A partir da 0.3.0, a versão de dados leva `eleicoes-pt-<versão>-candidaturas.zip` ao
   lado do arquivo de resultados, com as candidaturas, as pessoas e as ligações.
6. **O que não muda:** os campos publicados (nome, ato, órgão, território, lista, posição, efetivo
   ou suplente, eleito), a proibição de enriquecer, as regras de ligação entre atos, a lista de
   supressão fora do repositório e aplicada em todas as construções, nenhum nome em registos,
   mensagens de erro ou relatórios de qualidade, e nenhum ficheiro com nomes reais no Git.
7. **Cada publicação continua a ser um gesto do responsável:** `just publish` recusa correr sem
   `PUBLICAR=sim` e sem a lista de supressão.

## Consequências

- Publicar não se desfaz por inteiro: cópias feitas por terceiros e por motores de busca ficam fora
  do alcance do projeto.
- Os ficheiros de nomes do sítio (`dados/pessoas/`) são JSON: não levam `noindex`, e numa página de
  projeto do GitHub o `robots.txt` do sítio não vale (ADR 0013). Um motor de busca pode indexá-los.
- Um pedido de remoção aceite obriga a reconstruir os atos abrangidos, a republicar o sítio e a
  substituir o arquivo de candidaturas das versões que contenham o nome (ADR 0006).
- O contacto em privado exige conta no GitHub. Quem não a tem não tem canal privado; um endereço de
  correio do responsável resolveria isto e pode ser acrescentado a `docs/privacy.md`.
- O risco jurídico que o ADR 0006 descreve (o nome numa lista indica uma opinião política; a lei
  não impõe a publicação permanente dos candidatos não eleitos) mantém-se e é assumido pelo
  responsável.

## Alternativas consideradas

- **Manter o sítio sem listas até cumprir as quatro condições:** era o estado anterior; rejeitada
  pelo responsável.
- **Publicar só os eleitos:** menor exposição; já rejeitada no ADR 0006 e de novo agora.
- **Publicar em domínio próprio**, onde o `robots.txt` vale para os ficheiros de nomes: não há
  domínio; fica em aberto.
