"""Tests for the versioned manual corrections."""

from __future__ import annotations

from pathlib import Path

import pytest

from eleicoes_pt.overrides import Correcoes, OverrideError, load

ROW = """\
  - fonte: cne/al/2013/mapa_oficial.zip
    orgao: AM
    concelho: LAGOS
    freguesia: ""
    motivo: >-
      A linha tem votos numa coluna
      que nenhuma sigla explica.
    evidencia: O anexo só dá três listas.
"""
BLOCK = """\
  - fonte: cne/al/2013/mapa_oficial.zip
    orgao: AF
    concelho: LAGOS
    freguesia_no_mapa_iii: LUZES
    freguesia: LUZ
    motivo: O bloco tem outro nome.
    evidencia: É o único sem linha.
"""
PLACE = """\
  - fonte: cne/al/2005/mapa_oficial.pdf
    nivel: freguesia
    acima: VAGOS
    nome: Soza
    territorio: Sosa
    motivo: O mapa escreve de outro modo.
    evidencia: É a única sem bloco.
"""
UNREAD = """\
  - fonte: cne/al/2009/mapa_oficial.pdf
    orgao: AF
    distrito: Lisboa
    concelho: LISBOA
    freguesia: BEATO
    motivo: O mapa imprime dois nomes seguidos.
    evidencia: Página 545 do ficheiro.
"""


def write(directory: Path, body: str, ato_id: str = "al-2013-09-29") -> Path:
    (directory / f"{ato_id}.yaml").write_text(body, encoding="utf-8")
    return directory


def test_an_act_without_a_file_has_no_corrections(tmp_path: Path) -> None:
    assert load(tmp_path, "al-2013-09-29") == Correcoes()


def test_corrections_are_read_with_their_reason(tmp_path: Path) -> None:
    body = f"linhas_sem_votos:\n{ROW}blocos_de_eleitos:\n{BLOCK}"
    found = load(write(tmp_path, body), "al-2013-09-29")
    (row,) = found.linhas_sem_votos
    assert (row.orgao, row.concelho, row.freguesia) == ("AM", "LAGOS", "")
    assert row.nota() == (
        "A linha tem votos numa coluna que nenhuma sigla explica. O anexo só dá três listas."
    )
    (block,) = found.blocos_de_eleitos
    assert (block.freguesia_no_mapa_iii, block.freguesia) == ("LUZES", "LUZ")
    assert block.nota() == "O bloco tem outro nome. É o único sem linha."
    assert found.fontes == {"cne/al/2013/mapa_oficial.zip"}
    # A group may be present and empty.
    assert load(write(tmp_path, "linhas_sem_votos:\n"), "al-2013-09-29") == Correcoes()


def test_a_heading_of_elected_names_its_territory_or_none(tmp_path: Path) -> None:
    body = f"territorios_de_eleitos:\n{PLACE}" + PLACE.replace("Soza", "Bretanha").replace(
        "territorio: Sosa", 'territorio: ""'
    )
    found = load(write(tmp_path, body), "al-2013-09-29")
    named, aside = found.territorios_de_eleitos
    assert (named.nivel, named.acima, named.nome, named.territorio) == (
        "freguesia",
        "VAGOS",
        "Soza",
        "Sosa",
    )
    assert named.nota() == "O mapa escreve de outro modo. É a única sem bloco."
    assert (aside.nome, aside.territorio) == ("Bretanha", "")
    assert found.fontes == {"cne/al/2005/mapa_oficial.pdf"}


def test_a_block_that_is_not_read_is_named_by_its_heading(tmp_path: Path) -> None:
    municipal = UNREAD.replace("orgao: AF", "orgao: CM").replace("BEATO", '""')
    found = load(write(tmp_path, f"blocos_por_ler:\n{UNREAD}{municipal}"), "al-2013-09-29")
    parish, council = found.blocos_por_ler
    assert parish.chave() == ("AF", "LISBOA", "LISBOA", "BEATO")
    assert council.chave() == ("CM", "LISBOA", "LISBOA", "")
    assert (parish.motivo, parish.evidencia) == (
        "O mapa imprime dois nomes seguidos.",
        "Página 545 do ficheiro.",
    )
    assert found.fontes == {"cne/al/2009/mapa_oficial.pdf"}


@pytest.mark.parametrize(
    ("body", "message"),
    [
        ("territorios_de_eleitos:\n" + PLACE + PLACE, "named twice"),
        (
            "blocos_por_ler:\n" + UNREAD + UNREAD.replace("freguesia: BEATO", "freguesia: Beato"),
            "named twice",
        ),
        (
            "blocos_por_ler:\n" + UNREAD.replace("concelho: LISBOA", 'concelho: ""'),
            "concelho must be text and cannot be empty",
        ),
        ("blocos_por_ler:\n" + UNREAD + "    nomes: 2\n", "expected exactly the fields"),
        (
            "territorios_de_eleitos:\n" + PLACE + PLACE.replace("nome: Soza", "nome: SOZA"),
            "named twice",
        ),
        (
            "territorios_de_eleitos:\n" + PLACE.replace("nivel: freguesia", "nivel: distrito"),
            "territorios_de_eleitos of unknown levels",
        ),
        (
            "territorios_de_eleitos:\n" + PLACE.replace("nome: Soza", 'nome: ""'),
            "nome must be text and cannot be empty",
        ),
        ("- a\n- b\n", "expected a mapping with the keys"),
        ("valores:\n  - a\n", "expected a mapping with the keys"),
        ("linhas_sem_votos: texto\n", "linhas_sem_votos must be a list"),
        ("linhas_sem_votos:\n  - texto\n", r"linhas_sem_votos\[0\]: expected a mapping"),
        (
            "linhas_sem_votos:\n" + ROW.replace("    evidencia: O anexo só dá três listas.\n", ""),
            "expected exactly the fields",
        ),
        ("linhas_sem_votos:\n" + ROW + "    votos: 12\n", "expected exactly the fields"),
        (
            "linhas_sem_votos:\n" + ROW.replace("concelho: LAGOS", 'concelho: ""'),
            "concelho must be text and cannot be empty",
        ),
        (
            "linhas_sem_votos:\n" + ROW.replace("orgao: AM", "orgao: 3"),
            "orgao must be text and cannot be empty",
        ),
        ("linhas_sem_votos:\n" + ROW + ROW, "named twice"),
        (
            "blocos_de_eleitos:\n" + BLOCK.replace("freguesia_no_mapa_iii: LUZES", "outra: X"),
            "expected exactly the fields",
        ),
    ],
)
def test_a_malformed_file_is_refused(tmp_path: Path, body: str, message: str) -> None:
    with pytest.raises(OverrideError, match=message):
        load(write(tmp_path, body), "al-2013-09-29")


SWAPPED = """  - fonte: cne/al/2009/mapa_oficial.pdf
    orgao: AF
    distrito: Vila Real
    concelho: MONTALEGRE
    freguesia: CABRIL
    coluna: PCP-PEV
    lista: "[A]"
    motivo: O mapa imprime na coluna PCP-PEV os votos da coligação.
    evidencia: O anexo dá a coligação e a coluna [A] está vazia.
"""


def test_a_row_may_have_the_figures_of_a_list_under_the_column_of_another(tmp_path: Path) -> None:
    found = load(write(tmp_path, f"colunas_trocadas:\n{SWAPPED}"), "al-2013-09-29")
    (row,) = found.colunas_trocadas
    assert row.chave() == ("VILA REAL", "AF", "MONTALEGRE", "CABRIL")
    assert (row.coluna, row.lista) == ("PCP-PEV", "[A]")
    assert found.fontes == {"cne/al/2009/mapa_oficial.pdf"}

    with pytest.raises(OverrideError, match="named twice"):
        load(write(tmp_path, f"colunas_trocadas:\n{SWAPPED}{SWAPPED}"), "al-2013-09-29")

    same = SWAPPED.replace("PCP-PEV", "PS").replace("[A]", "PS")
    with pytest.raises(OverrideError, match="a column swapped with itself"):
        load(write(tmp_path, f"colunas_trocadas:\n{same}"), "al-2013-09-29")


RENAMED = """  - fonte: cne/al/2005/mapa_oficial.pdf
    concelho: ÉVORA
    freguesia: Bacelo
    territorio: Malagueira
    inscritos: "2317"
    parte: resultados
    motivo: O mapa imprime aqui o quadro da Malagueira.
    evidencia: A série confirma-o.
"""


def test_a_table_may_be_under_the_name_of_another_freguesia(tmp_path: Path) -> None:
    found = load(write(tmp_path, f"nomes_trocados:\n{RENAMED}"), "al-2013-09-29")
    (name,) = found.nomes_trocados
    assert (name.freguesia, name.territorio) == ("Bacelo", "Malagueira")
    assert found.fontes == {"cne/al/2005/mapa_oficial.pdf"}

    with pytest.raises(OverrideError, match="named twice"):
        load(write(tmp_path, f"nomes_trocados:\n{RENAMED}{RENAMED}"), "al-2013-09-29")

    other = RENAMED.replace("parte: resultados", "parte: votos")
    with pytest.raises(OverrideError, match="of a part that is not one of"):
        load(write(tmp_path, f"nomes_trocados:\n{other}"), "al-2013-09-29")
