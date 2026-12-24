# Contribuir

Obrigado pelo interesse. Há três formas de ajudar.

## Corrigir um dado

Abra um registo com o formulário «Correção de dados» e indique a fonte oficial que comprova a
correção. As correções manuais ficam em ficheiros versionados em `data/overrides/`, com a fonte e a
justificação; os dados processados nunca são editados à mão.

Pedidos sobre **dados pessoais** não se fazem em público: siga [docs/privacy.md](docs/privacy.md).

## Indicar uma fonte

Se conhece uma fonte oficial para uma lacuna listada em [docs/coverage.md](docs/coverage.md), abra um
registo com o endereço. Só entram fontes oficiais ou dados abertos com licença declarada; a
comunicação social serve apenas para validação cruzada.

## Alterar código

```bash
uv sync
```

```bash
uv run just setup
```

```bash
uv run just check
```

- Trabalhe num ramo e abra um pedido de integração; não há commits diretos em `main`.
- Mensagens de commit em inglês, no formato [Conventional Commits](https://www.conventionalcommits.org/).
- Código, comentários e mensagens em inglês britânico; documentação e site em português europeu;
  termos do domínio (`concelho`, `freguesia`, `lista`) em português.
- Cada analisador de uma fonte tem um teste com uma amostra pequena em `tests/fixtures/` (menos de
  1 MB). Os ficheiros em bruto ficam em `data/raw/`, fora do repositório.
- `just check` tem de passar antes de enviar. É o que a integração contínua executa.
- Nunca se inventam dados: o que a fonte não publica fica como lacuna.

As decisões de fundo estão em [docs/adr/](docs/adr/README.md). Uma alteração que as contrarie precisa
de uma nova decisão registada.

## Conduta

Este projeto segue o [código de conduta](CODE_OF_CONDUCT.md).
