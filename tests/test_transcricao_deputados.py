"""The deputies typed from maps that are images, with placeholder names."""

from __future__ import annotations

from copy import deepcopy
from datetime import date
from typing import Any

import pytest
import yaml

from eleicoes_pt.model import Parsed, ParseError
from eleicoes_pt.transcricao_deputados import MAX_BYTES, Documento, parse_deputados

MAPA = Documento("cne/ar/1976-04-25/mapa_oficial.pdf", "a" * 64)
DECLARACAO = Documento("cne/ar/1976-04-25/mapa_retificacao.pdf", "b" * 64)


def folha() -> dict[str, Any]:
    return {
        "ficheiro": MAPA.ficheiro,
        "sha256": MAPA.sha256,
        "publicacao": "Diário da República, n.º 1.",
        "data": date(1976, 4, 25),
        "deputados": 5,
        "retificacao": {
            "ficheiro": DECLARACAO.ficheiro,
            "sha256": DECLARACAO.sha256,
            "publicacao": "Diário da República, n.º 2.",
        },
        "circulos": [
            {
                "nome": "Aveiro",
                "deputados": 4,
                "listas": [
                    {
                        "titulo": "Partido Alfa",
                        "sigla": "PA",
                        "deputados": 3,
                        "eleitos": [
                            {"pagina": 1, "nome": "Pessoa Exemplo Um"},
                            {"pagina": 1, "duvida": "Letras apagadas."},
                            {"pagina": 2, "nome": "Pessoa Exemplo Três"},
                        ],
                    },
                    {
                        "titulo": "Partido Beta",
                        "sigla": "PB",
                        "deputados": 1,
                        "eleitos": [
                            {
                                "pagina": 2,
                                "nome": "Pessoa Exenplo Quatro",
                                "retificado": {"pagina": 1, "nome": "Pessoa Exemplo Quatro"},
                            }
                        ],
                    },
                ],
            },
            {
                "nome": "Fora da Europa",
                "deputados": 1,
                "listas": [
                    {
                        "titulo": "Partido Alfa",
                        "sigla": "PA",
                        "deputados": 1,
                        "eleitos": [{"pagina": 2, "nome": "Pessoa Exemplo Cinco"}],
                    }
                ],
            },
        ],
    }


def ler(row: object, retificacao: Documento | None = DECLARACAO) -> Parsed:
    return parse_deputados(
        yaml.safe_dump(row, allow_unicode=True).encode(),
        ato_id="ar-1976-04-25",
        data_ato=date(1976, 4, 25),
        mapa=MAPA,
        retificacao=retificacao,
        origem="t.yaml",
    )


def test_each_name_has_its_place_its_page_and_what_corrects_it() -> None:
    parsed = ler(folha())
    assert [(p.codigo, p.sigla, p.ordem, p.nivel, p.fonte_local) for p in parsed.eleitos] == [
        ("01", "PA", 1, "distrito", f"{MAPA.ficheiro}#p1"),
        ("01", "PA", 3, "distrito", f"{MAPA.ficheiro}#p2"),
        ("01", "PB", 1, "distrito", f"{MAPA.ficheiro}#p2; {DECLARACAO.ficheiro}#p1"),
        ("02", "PA", 1, "continente", f"{MAPA.ficheiro}#p2"),
    ]
    assert parsed.eleitos[2].nome == "Pessoa Exemplo Quatro"
    assert [(p.nivel, p.nome) for p in parsed.lugares] == [
        ("distrito", "Aveiro"),
        ("continente", "Fora da Europa"),
    ]
    assert "transcrição feita pelo projeto" in parsed.notas["nota transcrição"]
    assert "não estão carregados: 1." in parsed.notas["nota dúvidas"]
    assert "correções aplicadas: 1." in parsed.notas["nota retificação"]


def test_no_note_of_doubts_or_corrections_where_there_are_none() -> None:
    row = folha()
    row["retificacao"] = None
    del row["circulos"][0]["listas"][1]["eleitos"][0]["retificado"]
    row["circulos"][0]["listas"][0]["eleitos"][1] = {"pagina": 1, "nome": "Pessoa Exemplo Dois"}
    parsed = ler(row, None)
    assert len(parsed.eleitos) == 5
    assert set(parsed.notas) == {"nota transcrição", "nota eleitos"}


def test_a_name_taken_out_leaves_its_place_and_no_reason() -> None:
    row = folha()
    row["circulos"][0]["listas"][1]["eleitos"][0] = {"pagina": 2, "retirado": True}
    parsed = ler(row)
    assert [(p.sigla, p.ordem) for p in parsed.eleitos] == [("PA", 1), ("PA", 3), ("PA", 1)]
    assert "pedido de remoção: 1." in parsed.notas["nota retirados"]
    assert "não estão carregados: 1." in parsed.notas["nota dúvidas"]


def test_the_regions_are_constituencies() -> None:
    row = folha()
    row["circulos"][1]["nome"] = "Madeira"
    assert ler(row).lugares[1].nivel == "regiao"


LISTA = ("circulos", 0, "listas", 0)
CORRIGIDO = ("circulos", 0, "listas", 1, "eleitos", 0)


@pytest.mark.parametrize(
    ("path", "value", "message"),
    [
        (("sha256",), "c" * 64, "another file"),
        (("retificacao", "sha256"), "c" * 64, "another file"),
        (("retificacao",), None, "only the file or the catalogue"),
        (("data",), date(1979, 12, 2), "not of the election"),
        (("deputados",), 6, "seats where the map says"),
        (("circulos",), [], "not a list"),
        (("circulos", 0, "deputados"), 5, "do not add up"),
        (("circulos", 1, "nome"), "Aveiro", "constituency for the second time"),
        ((*LISTA, "sigla"), "PB", "a list for the second time"),
        ((*LISTA, "deputados"), 2, "names where the map says"),
        ((*LISTA, "deputados"), True, "not a number"),
        ((*LISTA, "eleitos", 0), "Pessoa Exemplo Um", "neither a name nor a doubt"),
        ((*LISTA, "eleitos", 0, "duvida"), "Texto.", "neither a name nor a doubt"),
        ((*LISTA, "eleitos", 0), {"pagina": 1, "retirado": False}, "neither a name nor a doubt"),
        ((*LISTA, "eleitos", 1, "duvida"), "Ou Pessoa Exenplo Quatro.", "names a deputy"),
        ((*LISTA, "eleitos", 0, "pagina"), 21, "not a page"),
        ((*LISTA, "eleitos", 0, "nome"), "Pessoa Exemplo 7", "eleitos.1."),
        ((*LISTA, "eleitos", 2, "nome"), "Pessoa Exemplo Um", "name for the second time"),
        ((*CORRIGIDO, "nome"), "Pessoa Exemplo Quatro", "changes nothing"),
        ((*CORRIGIDO, "retificado", "outro"), 1, "the fields must be"),
        (CORRIGIDO, {"pagina": 2, "nome": "Pessoa Exemplo Seis"}, "corrects no name"),
        (("publicacao",), "Sobre Pessoa Exemplo Um.", "names a deputy"),
    ],
)
def test_what_does_not_add_up_fails_without_a_name(
    path: tuple[str | int, ...], value: object, message: str
) -> None:
    row = deepcopy(folha())
    inner: Any = row
    for key in path[:-1]:
        inner = inner[key]
    inner[path[-1]] = value
    with pytest.raises(ParseError, match=message) as error:
        ler(row)
    assert "Exemplo" not in str(error.value)


def test_a_correction_needs_the_declaration() -> None:
    with pytest.raises(ParseError, match="no declaration that makes it"):
        ler(folha() | {"retificacao": None}, None)


def test_too_large() -> None:
    with pytest.raises(ParseError, match="larger than"):
        parse_deputados(
            b" " * (MAX_BYTES + 1),
            ato_id="ar-1976-04-25",
            data_ato=date(1976, 4, 25),
            mapa=MAPA,
            retificacao=None,
            origem="t.yaml",
        )
