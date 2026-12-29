# 0034 — Nomes apresentados com maiúsculas normalizadas

Estado: aceite (2026-12-29). Acrescenta ao [ADR 0006](0006-dados-pessoais.md) e ao
[ADR 0011](0011-candidaturas-e-pessoas.md): o nome publicado não é corrigido.

## Contexto

Cada fonte escreve os nomes à sua maneira. Os mapas das autárquicas de 2009 a 2025 e as listas das
legislativas de 2025 usam só maiúsculas; a maioria das outras usa maiúsculas iniciais; a relação de
presidentes de câmara de 1976 a 2001 põe em maiúsculas só o apelido, em parte das linhas. No sítio, a
mesma pessoa aparecia escrita de formas diferentes de um ato para o outro.

## Decisão

1. **`nome` não muda.** `candidatura` e `cargo_publicado` ganham `nome_apresentado`, derivado de `nome`
   na construção (`src/eleicoes_pt/nomes.py`).
2. **Só mudam maiúsculas e minúsculas.** Gralhas, acentos, espaços e pontuação ficam como na fonte. A
   verificação `nome-apresentado` falha se houver outra diferença.
3. **Regra:**
   - uma palavra toda em maiúsculas ou toda em minúsculas fica com maiúscula inicial, também depois de
     hífen, apóstrofo ou ponto;
   - «de», «da», «do», «das», «dos» e «e» ficam em minúsculas, exceto na primeira e na última palavra;
   - «D'» antes de um apelido fica «d'», a forma mais comum nas fontes que distinguem maiúsculas, exceto
     na primeira palavra;
   - uma palavra que já mistura maiúsculas e minúsculas não se altera.
4. **Um texto que não é só um nome fica como publicado:** com parênteses ou barra, ou com mais de onze
   palavras. São notas que a fonte deixou no campo do nome.
5. **O sítio mostra o nome apresentado** nas listas, na pesquisa e nos presidentes publicados. A página de
   uma pessoa mantém a coluna «Nome na fonte».
6. **Candidatos à Presidência da República:** são opções de voto e o nome está em `sigla`, que não muda. O
   sítio aplica-lhes a mesma regra ao mostrá-los; os CSV mantêm a forma publicada em `sigla`.

## Consequências

- Os atos têm de ser construídos outra vez. O sítio recusa tabelas sem a coluna.
- A ligação de pessoas e a supressão continuam a comparar sem maiúsculas nem acentos: nada muda nelas.
- Uma fonte só em maiúsculas não diz como se escreve um apelido como «McDonald» ou «van Dijk»: sai
  «Mcdonald» e «Van Dijk».
- Uma gralha continua visível, e pode notar-se mais: um «l» minúsculo no lugar de um «I» inicial dá «L».

## Alternativas consideradas

- **Tudo em maiúsculas:** sem casos ambíguos, mas perde o que as outras fontes distinguem e lê-se pior.
- **Maiúscula em todas as palavras, partículas incluídas:** altera nomes que as fontes já escrevem bem.
- **Substituir `nome`:** perde o que a fonte escreveu.
- **Usar a grafia de outra fonte para a mesma pessoa:** seria corrigir um nome com base numa ligação
  inferida.
