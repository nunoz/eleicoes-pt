"""The transcriptions of official maps that are images, with placeholder names."""

from __future__ import annotations

from datetime import date

import pytest
import yaml

from eleicoes_pt.model import Parsed, ParseError
from eleicoes_pt.transcricao import MAX_BYTES, parse_transcricao

FICHEIRO = "cne/pr/1976-06-27/mapa_oficial.pdf"
SHA = "a" * 64


def folha(**changes: object) -> dict[str, object]:
    return {
        "ficheiro": FICHEIRO,
        "sha256": SHA,
        "pagina": 3,
        "publicacao": "Diário da República, n.º 1.",
        "data": date(1976, 6, 27),
        "inscritos": 2000,
        "votantes": 1000,
        "participacao": 50.0,
        "brancos": 60,
        "nulos": 40,
        "validos": 900,
        "candidatos": [
            {"nome": "Pessoa Exemplo Alfa", "votos": 600, "percentagem": 66.67},
            {"nome": "Pessoa Exemplo Beta", "votos": 300, "percentagem": 33.33},
        ],
        "eleito": "Pessoa Exemplo Alfa",
        "observacao": None,
    } | changes


def ler(row: object) -> Parsed:
    return parse_transcricao(
        yaml.safe_dump(row, allow_unicode=True).encode(),
        ato_id="pr-1976-06-27",
        data_ato=date(1976, 6, 27),
        ficheiro=FICHEIRO,
        sha256=SHA,
        origem="t.yaml",
    )


def test_totals_candidates_and_elected() -> None:
    parsed = ler(folha())
    (total,) = parsed.resultados
    assert (total.inscritos, total.votantes, total.brancos, total.nulos) == (2000, 1000, 60, 40)
    assert (total.nivel, total.fonte_local) == ("total", f"{FICHEIRO}#p3")
    assert [o.votos for o in parsed.opcoes] == [600, 300]
    assert len(parsed.presidentes) == 1
    assert parsed.notas["apuramento"] == "definitivo"
    assert "transcritos pelo projeto" in parsed.notas["nota transcrição"]


def test_figures_the_page_does_not_print_stay_out() -> None:
    parsed = ler(folha(participacao=None, validos=None, observacao="Outra nota."))
    assert parsed.notas["nota observação"] == "Outra nota."


def test_a_first_round_elects_nobody() -> None:
    rows = [
        {"nome": f"Pessoa Exemplo {n}", "votos": 300, "percentagem": 33.33}
        for n in ("Alfa", "Beta", "Gama")
    ]
    parsed = ler(folha(candidatos=rows, eleito=None))
    assert not parsed.presidentes
    assert "nota segundo sufrágio" in parsed.notas


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"sha256": "b" * 64}, "another file"),
        ({"data": date(1980, 12, 7)}, "not of the election"),
        ({"votantes": 1001}, "are not the voters"),
        ({"inscritos": 900}, "more voters than electors"),
        ({"validos": 901}, "valid votes printed"),
        ({"participacao": 51.0}, "a percentage that is not"),
        ({"participacao": float("nan")}, "a percentage that is not"),
        ({"observacao": "Sobre Pessoa Exemplo Beta."}, "names a candidate"),
        ({"brancos": True}, "not a number"),
        ({"eleito": None}, "nobody elected"),
        ({"eleito": "Pessoa Exemplo Beta"}, "has not most of the votes"),
        ({"candidatos": []}, "without its candidates"),
        ({"outro": 1}, "the fields must be"),
    ],
)
def test_what_does_not_add_up_fails_without_a_name(
    changes: dict[str, object], message: str
) -> None:
    with pytest.raises(ParseError, match=message) as error:
        ler(folha(**changes))
    assert "Exemplo" not in str(error.value)


def test_not_yaml_and_too_large() -> None:
    def raw(content: bytes) -> None:
        parse_transcricao(
            content,
            ato_id="pr-1976-06-27",
            data_ato=date(1976, 6, 27),
            ficheiro=FICHEIRO,
            sha256=SHA,
            origem="t.yaml",
        )

    with pytest.raises(ParseError, match="not YAML") as error:
        raw(b"nome: [Pessoa Exemplo")
    assert "Exemplo" not in str(error.value)
    for content in (b"a: 1\na: 2", b"data: 1976-13-45", b"[" * 5000):
        with pytest.raises(ParseError, match="not YAML"):
            raw(content)
    with pytest.raises(ParseError, match="larger than"):
        raw(b" " * (MAX_BYTES + 1))
