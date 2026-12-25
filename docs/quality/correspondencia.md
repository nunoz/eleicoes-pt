# Correspondência entre territórios

Gerado por `uv run just territorios`. Não editar à mão.

Linhas: 21985.

Linhagens (um território seguido de lista em lista): 5510.

| De | Para | Nível | Relação | Linhas |
|---|---|---|---|---|
| 1981 | 1991 | concelho | igual (mesmo território, mesmo código e nome) | 303 |
| 1981 | 1991 | concelho | renomeado (mesmo território, nome diferente) | 2 |
| 1981 | 1991 | distrito | igual (mesmo território, mesmo código e nome) | 18 |
| 1981 | 1991 | freguesia | igual (mesmo território, mesmo código e nome) | 4036 |
| 1981 | 1991 | freguesia | renomeado (mesmo território, nome diferente) | 12 |
| 1981 | 1991 | ilha | igual (mesmo território, mesmo código e nome) | 11 |
| 1991 | 2001 | concelho | igual (mesmo território, mesmo código e nome) | 286 |
| 1991 | 2001 | concelho | recodificado (mesmo território, código diferente) | 19 |
| 1991 | 2001 | distrito | igual (mesmo território, mesmo código e nome) | 18 |
| 1991 | 2001 | freguesia | igual (mesmo território, mesmo código e nome) | 4010 |
| 1991 | 2001 | freguesia | recodificado (mesmo território, código diferente) | 152 |
| 1991 | 2001 | freguesia | renomeado (mesmo território, nome diferente) | 20 |
| 1991 | 2001 | ilha | igual (mesmo território, mesmo código e nome) | 2 |
| 1991 | 2001 | ilha | recodificado (mesmo território, código diferente) | 9 |
| 2001 | 2011 | concelho | igual (mesmo território, mesmo código e nome) | 308 |
| 2001 | 2011 | distrito | igual (mesmo território, mesmo código e nome) | 18 |
| 2001 | 2011 | freguesia | igual (mesmo território, mesmo código e nome) | 4236 |
| 2001 | 2011 | freguesia | renomeado (mesmo território, nome diferente) | 13 |
| 2001 | 2011 | ilha | igual (mesmo território, mesmo código e nome) | 10 |
| 2001 | 2011 | ilha | renomeado (mesmo território, nome diferente) | 1 |
| 2011 | 2021 | concelho | igual (mesmo território, mesmo código e nome) | 308 |
| 2011 | 2021 | distrito | igual (mesmo território, mesmo código e nome) | 18 |
| 2011 | 2021 | freguesia | agregado_em (agregado noutro, com outros) | 2062 |
| 2011 | 2021 | freguesia | desagregado_em (separado em vários, ou de um que acabou) | 1 |
| 2011 | 2021 | freguesia | igual (mesmo território, mesmo código e nome) | 2188 |
| 2011 | 2021 | freguesia | recodificado (mesmo território, código diferente) | 7 |
| 2011 | 2021 | freguesia | renomeado (mesmo território, nome diferente) | 8 |
| 2011 | 2021 | ilha | igual (mesmo território, mesmo código e nome) | 11 |
| 2011 | 2025 | freguesia | reposto_em (freguesia anterior a 2013 reposta em 2025) | 302 |
| 2021 | 2025 | concelho | igual (mesmo território, mesmo código e nome) | 308 |
| 2021 | 2025 | distrito | igual (mesmo território, mesmo código e nome) | 18 |
| 2021 | 2025 | freguesia | desagregado_em (separado em vários, ou de um que acabou) | 302 |
| 2021 | 2025 | freguesia | igual (mesmo território, mesmo código e nome) | 2957 |
| 2021 | 2025 | ilha | igual (mesmo território, mesmo código e nome) | 11 |

Linhas em que só parte do território passou para o seguinte: 11.

## Onde os dois documentos do INE divergem (2011 para 2021)

Vale a correspondência de 2013 (ADR 0019).

| Caso | Pares (código de 2011 → código de 2021) |
|---|---|
| Alinhados na lista de comparação, não na correspondência | 090315 → 090318, 090506 → 090507 |
| Um para um na correspondência, não alinhados na lista | 011001 → 011007, 011002 → 011005, 011003 → 011006, 011004 → 011008, 021008 → 021008, 060506 → 060522, 060510 → 060524, 090318 → 090318, 090507 → 090507, 141615 → 141203 |
