# ADR 0003 — Licenças e atribuição

Estado: aceite (2026-12-24)

Este registo descreve o que os textos consultados dizem e as escolhas do projeto. Não é aconselhamento
jurídico.

## Contexto

O repositório é público e redistribui código, um conjunto de dados derivado de fontes da Administração
Pública e geometrias derivadas da CAOP. Termos consultados em 2026-12-24:

| Fonte | Termos encontrados |
|---|---|
| SGMAI (`eleicoes.mai.gov.pt`, `sg.mai.gov.pt`) | Sem termos de reutilização; rodapé «Todos os direitos reservados» |
| CNE (`cne.pt`) | Sem termos de reutilização; rodapé de direitos de autor |
| Diário da República | Acesso universal e gratuito aos atos publicados; sem licença de reutilização própria |
| dados.gov.pt | CC BY 4.0 por omissão para dados de organismos do Estado; proíbe dados pessoais nos conjuntos |
| DGT (CAOP) | CC BY 4.0, com atribuição à DGT e indicação de alterações |
| INE (códigos territoriais) | CC BY 4.0, com a menção «Fonte: Instituto Nacional de Estatística, IP – Portugal» e indicação de modificações |
| `centraldedados/eleicoes-legislativas` | Declara PDDL no README; sem ficheiro de licença |
| `RuiNelson/EleicoesPortuguesas` | MIT |

Enquadramento legal: a Lei n.º 26/2016 (alterada pela Lei n.º 68/2021) permite reutilizar documentos
administrativos acessíveis (art. 19.º, n.º 1) sem autorização quando estão disponíveis na Internet,
salvo indicação em contrário (art. 21.º, n.º 1), e impede as entidades públicas de invocar o direito
do fabricante de bases de dados para restringir essa reutilização (art. 19.º, n.º 10). Quem reutiliza
não pode alterar a informação e deve mencionar sempre as fontes e a data da última atualização
(art. 19.º, n.º 5). Os documentos com dados pessoais têm regime próprio (art. 19.º, n.º 11, e
art. 20.º, alínea c)): ver ADR 0006.

## Decisão

- **Código:** licença MIT.
- **Dados compilados e acrescentos do projeto** (normalizações, correspondências, validações):
  CC BY 4.0, com três ressalvas escritas no `README` dos dados:
  1. licencia apenas direitos que o projeto detém; os textos oficiais continuam sem proteção;
  2. não concede qualquer direito sobre dados pessoais: quem reutiliza os nomes passa a ser
     responsável pelo seu tratamento;
  3. o material de terceiros mantém os termos de origem, listados por fonte.
- **Geometrias derivadas da CAOP:** CC BY 4.0, com a menção «Limites administrativos: CAOP
  (versão), Direção-Geral do Território, CC BY 4.0; geometria simplificada por este projeto».
- **Atribuição por fonte:** a tabela `fonte` é publicada e apresentada no site junto de cada
  resultado, com entidade, título, URL, data de consulta, data de atualização da fonte, se é oficial
  e se é apuramento provisório.
- **Cumprimento do art. 19.º, n.º 5:** os valores e as designações publicados pela fonte são
  guardados tal como estão, ao lado das formas normalizadas; as discrepâncias são reportadas e nunca
  corrigidas em silêncio; cada versão dos dados tem registo de alterações.
- **Fontes comunitárias:** usadas só como recurso (ADR 0004), com o aviso de licença do repositório
  de origem em `THIRD_PARTY_NOTICES.md` e o commit fixado.
- **Dependências:** apenas licenças permissivas (MIT, BSD, Apache-2.0, ISC, PSF, Zlib, CC0, Unlicense,
  OFL, Blue Oak) e MPL-2.0/LGPL como dependências não modificadas. GPL e AGPL ficam excluídas do
  código e do site construído. A lista é verificada por `scripts/check_licences.py` em `just check`.

## Consequências

- **Risco aceite e documentado:** o SGMAI e a CNE não publicam termos de reutilização. O projeto
  apoia-se na Lei n.º 26/2016 e não publica os ficheiros em bruto, apenas a sua origem. Um pedido
  escrito às duas entidades fecharia a dúvida; fica como passo recomendado ao responsável.
- Os conjuntos com nomes de pessoas não podem ser carregados no dados.gov.pt.
- Uma dependência fora da lista permitida exige um ADR novo.

## Alternativas consideradas

- **Apache-2.0 para o código:** acrescenta concessão expressa de patentes; pouco relevante num
  pipeline de dados pequeno, e a MIT coincide com a maioria das dependências.
- **CC0 para os dados:** não pode dispensar as condições de atribuição do INE e da DGT, pelo que
  induziria em erro.
- **ODbL:** a partilha nos mesmos termos cria atrito para jornalistas e investigadores.
