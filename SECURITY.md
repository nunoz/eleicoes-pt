# Segurança

## Reportar uma vulnerabilidade

Use o relato privado do GitHub: <https://github.com/nunoz/eleicoes-pt/security/advisories/new>.
Não abra um registo público. Indique o que encontrou, como reproduzir e o impacto que antevê.

Receberá uma resposta inicial no prazo de sete dias. Uma correção confirmada é publicada com
agradecimento a quem a reportou, salvo indicação em contrário.

## Âmbito

- O código do pipeline e do site neste repositório.
- O conjunto de dados publicado, se contiver informação que não devia ser pública.

Fora de âmbito: os sítios das fontes oficiais, que não são geridos por este projeto.

## Dados pessoais

Um pedido de retificação, oposição ou remoção de um nome não é uma vulnerabilidade: siga
[docs/privacy.md](docs/privacy.md). Uma fuga de dados pessoais para além dos previstos nesse
documento é, e deve ser reportada como acima.

## Práticas do projeto

- Sem segredos no repositório: `gitleaks` antes de cada commit e na integração contínua, com deteção
  de segredos e proteção de envio ativas no GitHub.
- Dependências fixadas em `uv.lock`, com licenças verificadas.
- Ficheiros descarregados são tratados como dados não confiáveis: soma de verificação, limites de
  tamanho e extração segura de arquivos.
- A integração contínua corre com permissões só de leitura, sem segredos e com ações fixadas por
  identificador de commit.
- O site não carrega scripts de terceiros, não usa cookies e não recolhe dados de quem o visita.
