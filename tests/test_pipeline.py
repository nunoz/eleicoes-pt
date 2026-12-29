"""End-to-end tests of build and validate, on the fixtures laid out as raw files."""

from __future__ import annotations

import dataclasses
import hashlib
from collections import Counter
from collections.abc import Iterator
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from conftest import pilot_data

from eleicoes_pt import cargos, manifest
from eleicoes_pt.atos import ATOS
from eleicoes_pt.build import SCHEMAS, BuildError, build
from eleicoes_pt.cli import main
from eleicoes_pt.model import ParseError
from eleicoes_pt.validate import (
    ValidationError,
    Verificacao,
    indice,
    passou,
    relatorio,
    validate,
)

A2017, A2021 = "al-2017-10-01", "al-2021-09-26"


def _prepare(root: Path, ato_id: str, monkeypatch: pytest.MonkeyPatch) -> Path:
    data, concelhos, freguesias = pilot_data(root, ato_id[3:7])
    monkeypatch.setitem(
        ATOS, ato_id, dataclasses.replace(ATOS[ato_id], concelhos=concelhos, freguesias=freguesias)
    )
    return data


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> Iterator[dict[str, Path]]:
    """Both pilot acts built once from the fixtures."""
    with pytest.MonkeyPatch.context() as patch:
        found: dict[str, Path] = {}
        for ato_id in (A2017, A2021):
            data = _prepare(tmp_path_factory.mktemp(ato_id), ato_id, patch)
            build(ato_id, data)
            found[ato_id] = data
        yield found


def table(data: Path, ato_id: str, name: str) -> list[dict[str, object]]:
    return pq.read_table(data / "processed" / ato_id / f"{name}.parquet").to_pylist()


def by_id(results: list[Verificacao]) -> dict[str, Verificacao]:
    return {r.id: r for r in results}


def test_build_writes_every_table_with_its_schema(built: dict[str, Path]) -> None:
    directory = built[A2021] / "processed" / A2021
    assert sorted(p.stem for p in directory.glob("*.parquet")) == sorted(SCHEMAS)
    assert not list(directory.glob("*.part"))
    for name, schema in SCHEMAS.items():
        assert pq.read_schema(directory / f"{name}.parquet").equals(schema), name
    assert table(built[A2021], A2021, "ato") == [
        {
            "ato_id": A2021,
            "tipo": "AL",
            "data": ATOS[A2021].data,
            "designacao": "Eleições autárquicas de 26 de setembro de 2021",
            "ambito": "nacional",
        }
    ]


def test_every_source_is_described(built: dict[str, Path]) -> None:
    fontes = {str(f["fonte_id"]): f for f in table(built[A2021], A2021, "fonte")}
    assert sorted(fontes) == [
        f"{A2021}/cne-mapa",
        f"{A2021}/sgmai-af",
        f"{A2021}/sgmai-am",
        f"{A2021}/sgmai-cm",
        "territorio/ine-1960-2021",
    ]
    cne = fontes[f"{A2021}/cne-mapa"]
    assert (cne["entidade"], cne["tipo"], cne["apuramento"]) == ("CNE", "oficial", "definitivo")
    assert str(cne["url"]).startswith("https://www.cne.pt/")
    assert len(str(cne["sha256"])) == 64
    sgmai = fontes[f"{A2021}/sgmai-af"]
    assert (sgmai["apuramento"], sgmai["atualizado"]) == ("provisorio", "17 de outubro de 2021")
    notas = table(built[A2021], A2021, "fonte_nota")
    first = next(n for n in notas if n["marcador"] == "(1)")
    assert str(first["texto"]).startswith("Sever do Vouga/A.F. Cedrim e Paradela")


def test_sources_are_kept_side_by_side(built: dict[str, Path]) -> None:
    rows = [
        r
        for r in table(built[A2021], A2021, "resultado_fonte")
        if (r["orgao"], r["territorio_id"]) == ("CM", "051000")
    ]
    assert {r["fonte_id"]: (r["apuramento"], r["votantes"], r["mandatos"]) for r in rows} == {
        f"{A2021}/cne-mapa": ("definitivo", 1980, None),
        f"{A2021}/sgmai-cm": ("provisorio", 1980, 5),
    }
    assert all(r["fonte_local"] for r in table(built[A2021], A2021, "resultado_opcao_fonte"))


def test_the_definitive_source_has_precedence(built: dict[str, Path]) -> None:
    chosen = {
        (r["orgao"], r["territorio_id"]): r["fonte_id"]
        for r in table(built[A2021], A2021, "resultado")
    }
    assert chosen[("CM", "051000")] == f"{A2021}/cne-mapa"
    assert chosen[("AF", "0302FB")] == f"{A2021}/cne-mapa"
    # Only the provisional source has the câmara by freguesia, the totals and Corvo.
    assert chosen[("CM", "051001")] == f"{A2021}/sgmai-cm"
    assert chosen[("AM", "PT")] == f"{A2021}/sgmai-am"
    assert chosen[("AF", "490101")] == f"{A2021}/sgmai-af"
    options = table(built[A2021], A2021, "resultado_opcao")
    sources = {
        o["fonte_id"] for o in options if (o["orgao"], o["territorio_id"]) == ("CM", "051000")
    }
    assert sources == {f"{A2021}/cne-mapa"}


def test_elected_people_carry_only_the_allowed_fields(built: dict[str, Path]) -> None:
    people = table(built[A2021], A2021, "candidatura")
    assert len(people) == 425
    assert len({p["candidatura_id"] for p in people}) == len(people)
    assert all(p["eleito"] and str(p["nome"]).startswith("PESSOA FICTICIA") for p in people)
    assert all(str(p["nome_apresentado"]).startswith("Pessoa Ficticia ") for p in people)
    plenary = [p for p in people if p["territorio_id"] == "051002"]
    assert [(p["sigla"], p["sigla_chave"], p["ordem"]) for p in plenary] == [
        (None, None, 1),
        (None, None, 2),
        (None, None, 3),
    ]
    # The identifier names the source: another one may give the same list its own way.
    assert plenary[0]["candidatura_id"] == f"{A2021}/cne-mapa/AF/051002/-/001"
    # A map of those elected does not say whether a name was effective on its list.
    assert {p["efetivo"] for p in people} == {None}


def test_wrong_printed_codes_are_resolved_by_name_and_recorded(built: dict[str, Path]) -> None:
    aliases = [a for a in table(built[A2017], A2017, "territorio_alias") if a["metodo"] == "nome"]
    found = {(a["orgao"], a["codigo_fonte"], a["nome_fonte"]): a["territorio_id"] for a in aliases}
    assert found == {
        ("CM", "030000", "ALJUSTREL"): "020100",
        ("AM", "040000", "ALJUSTREL"): "020100",
        ("AF", "050000", "ERVIDEL"): "020102",
        ("AF", "060000", "MESSEJANA"): "020103",
        ("AF", "070000", "SÃO JOÃO DE NEGRILHOS"): "020104",
        ("AF", "080000", "UNIÃO DAS FREGUESIAS DE ALJUSTREL E RIO DE MOINHOS"): "020106",
    }
    assert {a["fonte_id"] for a in aliases} == {f"{A2017}/cne-mapa"}
    people = [
        p for p in table(built[A2017], A2017, "candidatura") if p["territorio_id"] == "020102"
    ]
    assert len(people) == 7


def test_build_is_deterministic(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    data = _prepare(tmp_path, A2021, monkeypatch)
    directory = data / "processed" / A2021

    def digests() -> dict[str, str]:
        return {
            p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(directory.iterdir())
        }

    counts = build(A2021, data)
    first = digests()
    assert build(A2021, data) == counts
    assert digests() == first
    assert counts["resultado_fonte"] == counts["territorio_alias"]


def test_build_refuses_files_that_differ_from_the_manifest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = _prepare(tmp_path, A2021, monkeypatch)
    with pytest.raises(BuildError, match="unknown act"):
        build("al-1900-01-01", data)

    target = data / "raw" / "sgmai/al/2021/resultados_CM_2021.xlsx"
    original = target.read_bytes()
    target.write_bytes(original + b"x")
    with pytest.raises(BuildError, match="bytes on disk"):
        build(A2021, data)
    target.write_bytes(original)

    entries = manifest.load(data / "manifest.yaml")
    del entries["sgmai/al/2021/resultados_CM_2021.xlsx"]
    manifest.save(data / "manifest.yaml", entries)
    with pytest.raises(BuildError, match="not in the manifest"):
        build(A2021, data)


def test_build_refuses_a_file_for_another_act(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = _prepare(tmp_path, A2021, monkeypatch)
    monkeypatch.setitem(ATOS, A2021, dataclasses.replace(ATOS[A2021], data=ATOS[A2017].data))
    with pytest.raises(ParseError, match="the file is for 2021-09-26, expected 2017-10-01"):
        build(A2021, data)


def test_build_refuses_a_territory_list_that_does_not_fit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = _prepare(tmp_path, A2021, monkeypatch)
    monkeypatch.setitem(ATOS, A2021, dataclasses.replace(ATOS[A2021], concelhos=308))
    with pytest.raises(BuildError, match="the act expects 308"):
        build(A2021, data)


def test_build_fails_on_a_row_it_cannot_place(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The 2021 fixtures against a territory list cut for 2017: some rows have no territory.
    data, concelhos, freguesias = pilot_data(tmp_path, "2017")
    other, _, _ = pilot_data(tmp_path / "other", "2021")
    for relative in ("sgmai/al/2021", "cne/al/2021"):
        (data / "raw" / relative).parent.mkdir(parents=True, exist_ok=True)
        (other / "raw" / relative).rename(data / "raw" / relative)
    entries = manifest.load(data / "manifest.yaml")
    entries.update(
        {k: v for k, v in manifest.load(other / "manifest.yaml").items() if "/2021/" in k}
    )
    manifest.save(data / "manifest.yaml", entries)
    monkeypatch.setitem(
        ATOS, A2021, dataclasses.replace(ATOS[A2021], concelhos=concelhos, freguesias=freguesias)
    )
    with pytest.raises(BuildError, match="'Anadia' is not a concelho of the reference list"):
        build(A2021, data)


def test_validation_passes_and_reports_what_the_sources_get_wrong(built: dict[str, Path]) -> None:
    results = validate(A2021, built[A2021])
    found = by_id(results)
    assert passou(results)
    for check in (
        "chaves-unicas",
        "proveniencia",
        "territorio-conhecido",
        "cobertura",
        "dados-pessoais",
    ):
        assert found[check].gravidade == "erro"
        assert found[check].linhas == []
    assert found["sem-definitivo"].linhas == [
        ("AF", "490101", "Corvo", "Não existem orgãos de freguesia")
    ]
    assert found["votantes-inscritos"].linhas == []
    assert found["soma-votos"].linhas == []
    # Sangalhos: map II gives the PS no seat; Cedrim e Paradela: the map says so in a note.
    assert [(r[1], r[2]) for r in found["dhondt"].linhas] == [("AF", "010309")]
    assert "PS: 0 publicados, 1 pelo método" in str(found["dhondt"].linhas[0][3])
    assert [(r[1], r[2], r[4]) for r in found["dhondt-com-nota"].linhas] == [
        ("AF", "011710", "nota (1)")
    ]
    assert found["eleitos-sem-lista"].linhas == [(f"{A2021}/cne-mapa", "AF", "051002", 3)]
    mismatched = {(r[1], r[2], r[3]): (r[4], r[5]) for r in found["eleitos-mandatos"].linhas}
    assert mismatched[("AF", "010309", "PS")] == (0, 1)
    assert mismatched[("CM", "020500", "PPD/PSD.CDS-PP.IL.A")] == (1, 0)
    assert found["territorio-por-nome"].linhas == []
    # The fixtures are cuts, so the totals cannot equal the sum of the rows kept.
    assert found["soma-filhos"].linhas


def test_validation_compares_provisional_and_definitive(built: dict[str, Path]) -> None:
    found = by_id(validate(A2017, built[A2017]))
    assert found["provisorio-definitivo"].colunas[:4] == (
        "orgao",
        "territorio_id",
        "inscritos_prov",
        "inscritos_def",
    )
    assert len(found["territorio-por-nome"].linhas) == 6
    assert found["dhondt"].linhas == []
    assert all(len(row) == 7 for row in found["provisorio-definitivo-listas"].linhas)


def _rewrite(
    data: Path, name: str, rows: list[dict[str, object]], schema: pa.Schema | None = None
) -> None:
    path = data / "processed" / A2021 / f"{name}.parquet"
    pq.write_table(pa.Table.from_pylist(rows, schema=schema or SCHEMAS[name]), path)


def test_validation_fails_on_broken_tables(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    data = _prepare(tmp_path, A2021, monkeypatch)
    with pytest.raises(ValidationError, match="run `eleicoes-pt build"):
        validate(A2021, data)
    with pytest.raises(ValidationError, match="unknown act"):
        validate("al-1900-01-01", data)
    build(A2021, data)

    people = table(data, A2021, "candidatura")
    people.append(dict(people[0]))
    people[1]["fonte_local"] = " "
    people[2]["fonte_id"] = "somewhere/else"
    people[3]["territorio_id"] = "999999"
    people[4]["nome_apresentado"] = "Outra Pessoa"
    wider = SCHEMAS["candidatura"].append(pa.field("data_nascimento", pa.string()))
    _rewrite(data, "candidatura", people, wider)

    results = [
        r
        for r in table(data, A2021, "resultado")
        if (r["orgao"], r["territorio_id"]) != ("CM", "051000")
    ]
    more_voters = next(r for r in results if r["votantes"] and r["orgao"] == "AM")
    more_voters["votantes"] = int(str(more_voters["inscritos"])) + 1
    _rewrite(data, "resultado", results)
    sources = table(data, A2021, "resultado_fonte")
    odd = next(r for r in sources if r["votantes"])
    odd["votantes"] = int(str(odd["inscritos"])) + 1
    _rewrite(data, "resultado_fonte", sources)

    outcome = validate(A2021, data)
    found = by_id(outcome)
    assert not passou(outcome)
    assert ("candidatura", people[0]["candidatura_id"], 2) in found["chaves-unicas"].linhas
    assert {r[0] for r in found["proveniencia"].linhas} == {"candidatura"}
    assert len(found["proveniencia"].linhas) == 2
    assert found["territorio-conhecido"].linhas == [("candidatura", "999999")]
    assert found["dados-pessoais"].linhas == [("data_nascimento",)]
    # The row is named by its identifier, never by the name.
    assert found["nome-apresentado"].linhas == [("candidatura", people[4]["candidatura_id"])]
    assert [r[:2] for r in found["cobertura"].linhas] == [("CM", "concelho")]
    assert len(found["votantes-inscritos"].linhas) == 1
    assert found["soma-votos"].linhas


def test_report_is_a_portuguese_markdown_document(built: dict[str, Path]) -> None:
    results = validate(A2021, built[A2021])
    text = relatorio(ATOS[A2021], built[A2021], results, exemplos=3)
    assert text.startswith("# Qualidade dos dados — Eleições autárquicas de 26 de setembro de 2021")
    assert "**Resultado: aprovado** — 0 erros" in text
    assert "## Fontes" in text and "https://www.cne.pt/" in text
    assert "| `dhondt` | aviso | 1 |" in text
    assert "casos; os primeiros 3:" in text
    assert "## Notas das fontes" in text and "Cedrim e Paradela" in text
    assert "PESSOA FICTICIA" not in text  # the report names no one
    assert relatorio(ATOS[A2021], built[A2021], results, exemplos=3) == text


def test_command_line_builds_validates_and_reports(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = _prepare(tmp_path, A2021, monkeypatch)
    report = tmp_path / "docs" / "quality" / f"{A2021}.md"
    assert main(["--data", str(data), "validate", A2021]) == 1  # nothing built yet
    assert main(["--data", str(data), "build", A2021]) == 0
    assert main(["--data", str(data), "validate", A2021, "--report", str(report)]) == 0
    assert report.read_text(encoding="utf-8").startswith("# Qualidade dos dados")
    # The index of the reports is rewritten with them, and lists nothing else.
    (report.parent / "objectives.md").write_text("# Objetivos\n", encoding="utf-8")
    index = (report.parent / "README.md").read_text(encoding="utf-8")
    assert indice(report.parent) == index
    rows = [line for line in index.splitlines() if line.startswith("| Eleições")]
    warnings = sum(len(r.linhas) for r in validate(A2021, data) if r.gravidade == "aviso")
    assert len(rows) == 1
    assert rows[0].endswith(f"| aprovado | 0 | {warnings} | [{A2021}]({A2021}.md) |")

    people = table(data, A2021, "candidatura")
    people.append(dict(people[0]))
    _rewrite(data, "candidatura", people)
    assert main(["--data", str(data), "validate", A2021]) == 1

    (data / "raw" / "cne/al/2021/mapa_oficial.zip").write_bytes(b"not the file in the manifest")
    assert main(["--data", str(data), "build", A2021]) == 1


def test_corrections_are_checked_against_the_act(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = _prepare(tmp_path, A2021, monkeypatch)
    overrides = data / "overrides"
    overrides.mkdir()
    entry = (
        "linhas_sem_votos:\n"
        "  - fonte: {fonte}\n"
        "    orgao: CM\n"
        "    concelho: ANADIA\n"
        '    freguesia: ""\n'
        "    motivo: Motivo.\n"
        "    evidencia: Evidência.\n"
    )
    file = overrides / f"{A2021}.yaml"
    file.write_text("linhas_sem_votos: texto\n", encoding="utf-8")
    with pytest.raises(BuildError, match="linhas_sem_votos must be a list"):
        build(A2021, data)
    file.write_text(entry.format(fonte="cne/al/2017/mapa_oficial.zip"), encoding="utf-8")
    with pytest.raises(BuildError, match="corrections for files the act does not use"):
        build(A2021, data)
    swapped = entry.format(fonte="cne/al/2021/mapa_oficial.zip").replace(
        "linhas_sem_votos", "colunas_trocadas"
    )
    file.write_text(
        f"{swapped}    distrito: Aveiro\n    coluna: PS\n    lista: PND\n", encoding="utf-8"
    )
    with pytest.raises(BuildError, match="corrections of columns for files not read by them"):
        build(A2021, data)
    # The row reads as printed: a correction that sets it aside is stale.
    file.write_text(entry.format(fonte="cne/al/2021/mapa_oficial.zip"), encoding="utf-8")
    with pytest.raises(ParseError, match="reads as printed; its correction is stale"):
        build(A2021, data)


def test_the_presidents_are_derived_from_the_map_and_marked(built: dict[str, Path]) -> None:
    derived = table(built[A2021], A2021, "cargo_derivado")
    people = {p["candidatura_id"]: p for p in table(built[A2021], A2021, "candidatura")}
    assert Counter(d["cargo"] for d in derived) == {
        "presidente-da-camara": 9,
        "presidente-da-junta": 10,
    }
    assert ("CM", "051000", "PPD/PSD", 1213) in {
        (d["orgao"], d["territorio_id"], d["sigla"], d["votos"]) for d in derived
    }
    # The freguesia with a plenary has elected people and no president derived.
    assert "051002" not in {d["territorio_id"] for d in derived}
    assert {d["regra"] for d in derived} == {"primeiro-eleito-da-lista-mais-votada"}
    assert {d["fonte_id"] for d in derived} == {f"{A2021}/cne-mapa"}
    for row in derived:
        person = people[str(row["candidatura_id"])]
        assert (person["eleito"], person["ordem"]) == (True, 1)
        assert person["sigla_chave"] == row["sigla_chave"]
    found = by_id(validate(A2021, built[A2021]))
    assert found["cargo-derivado"].linhas == []
    assert found["presidente-derivado-outra-fonte"].linhas == []


def test_validation_fails_on_an_office_not_derived_from_a_first_elected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = _prepare(tmp_path, A2021, monkeypatch)
    build(A2021, data)
    derived = table(data, A2021, "cargo_derivado")
    second = next(
        p["candidatura_id"]
        for p in table(data, A2021, "candidatura")
        if (p["orgao"], p["territorio_id"], p["ordem"]) == ("CM", "051000", 2)
    )
    moved = next(d for d in derived if (d["orgao"], d["territorio_id"]) == ("CM", "051000"))
    moved["candidatura_id"] = second
    derived.append(dict(derived[0]))
    # Another list of the place has more votes than the one the row names.
    fewer = next(d for d in derived if (d["orgao"], d["territorio_id"]) == ("CM", "110600"))
    fewer["votos"] = 1
    # An office of the other organ.
    other = next(d for d in derived if (d["orgao"], d["territorio_id"]) == ("AF", "051001"))
    other["cargo"] = "presidente-da-camara"
    _rewrite(data, "cargo_derivado", derived)
    outcome = validate(A2021, data)
    assert not passou(outcome)
    assert sorted(row[1:] for row in by_id(outcome)["cargo-derivado"].linhas) == [
        (derived[0]["orgao"], derived[0]["territorio_id"], None, "repetido"),
        ("AF", "051001", other["candidatura_id"], "cargo de outro órgão"),
        ("CM", "051000", second, "sem primeiro eleito"),
        ("CM", "110600", fewer["candidatura_id"], "não é a lista mais votada"),
    ]


def test_a_name_left_out_has_no_office_and_its_place_is_not_named(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = _prepare(tmp_path, A2021, monkeypatch)
    build(A2021, data)
    fonte_id = f"{A2021}/cne-mapa"
    president = next(
        d for d in table(data, A2021, "cargo_derivado") if d["territorio_id"] == "051000"
    )
    # What a build leaves when the first name of the most voted list asked to be left out (the
    # placeholder names of the fixture are one name to the suppression list, so it is not used).
    people = [
        p
        for p in table(data, A2021, "candidatura")
        if p["candidatura_id"] != president["candidatura_id"]
    ]
    _rewrite(data, "candidatura", people)
    assert cargos.derivar(people, table(data, A2021, "resultado_opcao_fonte")) == [
        d for d in table(data, A2021, "cargo_derivado") if d != president
    ]  # the second name of the list is not promoted
    _rewrite(
        data, "cargo_derivado", [d for d in table(data, A2021, "cargo_derivado") if d != president]
    )
    named = by_id(validate(A2021, data))["presidente-por-derivar"].linhas
    assert (fonte_id, "CM", "051000", "PPD/PSD", 1, 1) in named
    notes = table(data, A2021, "fonte_nota")
    notes.append({"fonte_id": fonte_id, "marcador": "supressao", "texto": "1 nome(s)"})
    _rewrite(data, "fonte_nota", notes)
    counted = by_id(validate(A2021, data))["presidente-por-derivar"].linhas
    # With names left out of the source, the report counts the place and names neither it nor
    # its list.
    assert (fonte_id, "CM", None, None, 1, 1) in counted
    assert all(row[2] != "051000" for row in counted)
