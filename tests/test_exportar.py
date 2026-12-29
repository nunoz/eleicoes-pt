"""The release package: what a version of the data set publishes."""

from __future__ import annotations

import csv
import gzip
import hashlib
import io
import zipfile
from datetime import date
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from eleicoes_pt import build, cli, correspondencia, pessoas, siglas
from eleicoes_pt import exportar as modulo
from eleicoes_pt.atos import ATOS
from eleicoes_pt.exportar import EM_CSV, RESULTADOS, ExportError, exportar

AL = "al-2021-09-26"
AR = "ar-2024-03-10"
NOME = "Pessoa Fictícia Um"


def _tabelas(data: Path, ato_id: str, **tables: list[dict[str, object]]) -> None:
    folder = data / "processed" / ato_id
    folder.mkdir(parents=True)
    for name, schema in build.SCHEMAS.items():
        rows = tables.get(name, [])
        pq.write_table(pa.Table.from_pylist(rows, schema=schema), folder / f"{name}.parquet")


@pytest.fixture
def data(tmp_path: Path) -> Path:
    """Lay out two small built acts, one with a candidacy, and the tables of people."""
    root = tmp_path / "data"
    for ato_id, tipo in ((AL, "AL"), (AR, "AR")):
        _tabelas(
            root,
            ato_id,
            ato=[
                {
                    "ato_id": ato_id,
                    "tipo": tipo,
                    "data": ATOS[ato_id].data,
                    "designacao": "Ato, «x»",
                }
            ],
            fonte=[
                {"fonte_id": f"{ato_id}/sgmai", "entidade": "SGMAI", "tipo": "oficial"},
                {"fonte_id": f"{ato_id}/outra", "entidade": "Comunidade", "tipo": "comunitaria"},
            ],
            territorio=[{"territorio_id": "PT", "nivel": "pais", "nome": "Portugal"}],
            resultado=[
                {
                    "ato_id": ato_id,
                    "orgao": tipo,
                    "territorio_id": "PT",
                    "votantes": 10,
                    "nulos": None,
                }
            ],
            resultado_opcao=[
                {"ato_id": ato_id, "orgao": tipo, "territorio_id": "PT", "sigla": "A", "votos": 7}
            ],
            candidatura=[{"candidatura_id": "c1", "ato_id": ato_id, "nome": NOME}]
            if tipo == "AL"
            else [],
        )
    folder = root / "processed" / pessoas.PASTA
    folder.mkdir()
    for name, schema in pessoas.SCHEMAS.items():
        pq.write_table(pa.Table.from_pylist([], schema=schema), folder / f"{name}.parquet")
    (root / "manifest.yaml").write_text("ficheiros: []\n", encoding="utf-8")
    return root


def _membros(path: Path) -> dict[str, bytes]:
    with zipfile.ZipFile(path) as archive:
        return {info.filename: archive.read(info) for info in archive.infolist()}


def test_the_results_archive_has_every_table_and_no_name(data: Path, tmp_path: Path) -> None:
    out = tmp_path / "dist"
    sizes = exportar(data, out, "0.1.0", completo=False)
    name = "eleicoes-pt-0.1.0-resultados.zip"
    assert sorted(sizes) == ["SHA256SUMS", name]
    assert sorted(path.name for path in out.iterdir()) == ["SHA256SUMS", name]
    content = (out / name).read_bytes()
    assert sizes[name] == len(content)
    assert (out / "SHA256SUMS").read_text() == f"{hashlib.sha256(content).hexdigest()}  {name}\n"

    members = _membros(out / name)
    expected = {f"{ato_id}/{table}.parquet" for ato_id in (AL, AR) for table in RESULTADOS}
    expected |= {f"csv/{table}.csv.gz" for table in EM_CSV} | {"LEIA-ME.md", "manifest.yaml"}
    assert set(members) == expected
    assert (
        members[f"{AL}/resultado.parquet"]
        == (data / "processed" / AL / "resultado.parquet").read_bytes()
    )
    for body in members.values():
        assert NOME.encode() not in body
    rows = list(csv.reader(io.StringIO(gzip.decompress(members["csv/resultado.csv.gz"]).decode())))
    assert rows[0][:4] == ["ato_id", "orgao", "territorio_id", "nivel"]
    assert [row[:3] for row in rows[1:]] == [[AL, "AL", "PT"], [AR, "AR", "PT"]]  # oldest first
    assert rows[1][rows[0].index("votantes")] == "10" and rows[1][rows[0].index("nulos")] == ""
    acts = list(csv.reader(io.StringIO(gzip.decompress(members["csv/ato.csv.gz"]).decode())))
    assert acts[1] == [AL, "AL", "2021-09-26", "Ato, «x»", ""]
    places = list(
        csv.reader(io.StringIO(gzip.decompress(members["csv/territorio.csv.gz"]).decode()))
    )
    assert places[0][:2] == ["ato_id", "territorio_id"] and len(places) == 3
    text = members["LEIA-ME.md"].decode()
    assert "# eleicoes-pt 0.1.0 — resultados" in text
    assert "2 atos eleitorais e 2 resultados" in text
    assert (
        "- Comunidade (não oficial): 2 fontes de atos\n- SGMAI (oficial): 2 fontes de atos" in text
    )
    assert "não tem a tabela de candidaturas" in text and "CC BY 4.0" in text

    again = tmp_path / "again"
    exportar(data, again, "0.1.0", completo=False)
    assert (again / name).read_bytes() == content  # the same bytes for the same tables


def test_the_tables_across_acts_go_with_the_results(
    data: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(modulo, "_atos", lambda data, completo: [AL, AR])
    with pytest.raises(ExportError, match="territories across lists is missing"):
        exportar(data, tmp_path / "sem", "0.1.0")
    path = data / "processed" / correspondencia.PASTA / f"{correspondencia.TABELA}.parquet"
    path.parent.mkdir(parents=True)
    pq.write_table(correspondencia.tabela([]), path)
    with pytest.raises(ExportError, match="tables of the siglas are missing"):
        exportar(data, tmp_path / "sem", "0.1.0")
    folder = data / "processed" / siglas.PASTA
    folder.mkdir()
    for name, schema in siglas.SCHEMAS.items():
        pq.write_table(pa.Table.from_pylist([], schema=schema), folder / f"{name}.parquet")
    exportar(data, tmp_path / "com", "0.1.0")
    members = _membros(tmp_path / "com" / "eleicoes-pt-0.1.0-resultados.zip")
    assert {f"_partidos/{name}.parquet" for name in siglas.SCHEMAS} <= set(members)
    assert members["_territorio/territorio_correspondencia.parquet"] == path.read_bytes()
    assert "territorio_correspondencia.parquet" in members["LEIA-ME.md"].decode()


def test_names_are_written_only_on_request_and_with_the_suppression_list(
    data: Path, tmp_path: Path
) -> None:
    out = tmp_path / "dist"
    with pytest.raises(ExportError, match="suppression list"):
        exportar(data, out, "0.1.0", com_pessoas=True, completo=False)
    assert not out.exists()
    (data / "overrides").mkdir()
    (data / "overrides" / "supressao.yaml").write_text("nomes: []\n", encoding="utf-8")
    sizes = exportar(data, out, "0.1.0", com_pessoas=True, completo=False)
    name = "eleicoes-pt-0.1.0-candidaturas.zip"
    assert sorted(sizes) == ["SHA256SUMS", name, "eleicoes-pt-0.1.0-resultados.zip"]
    members = _membros(out / name)
    assert sorted(members) == [
        "LEIA-ME.md",
        "_pessoas/pessoa.parquet",
        "_pessoas/pessoa_ligacao.parquet",
        f"{AL}/candidatura.parquet",  # the act without candidacies is left out
        f"{AL}/cargo_derivado.parquet",  # what the project derives goes with the names
        f"{AL}/cargo_publicado.parquet",
    ]
    text = members["LEIA-ME.md"].decode()
    assert "1 candidaturas com nome e 0 cargos publicados" in text and "## Dados pessoais" in text
    # the note lists the files of this archive, not those of the results
    assert "_pessoas/pessoa_ligacao.parquet" in text
    assert "csv/" not in text and "manifest.yaml" not in text and "_territorio" not in text
    assert len((out / "SHA256SUMS").read_text().splitlines()) == 2
    for body in _membros(out / "eleicoes-pt-0.1.0-resultados.zip").values():
        assert NOME.encode() not in body

    (data / "processed" / pessoas.PASTA / "pessoa.parquet").unlink()
    with pytest.raises(ExportError, match="eleicoes-pt link"):
        exportar(data, out, "0.1.0", com_pessoas=True, completo=False)


@pytest.mark.parametrize("table", ["candidatura", "cargo_publicado"])
def test_a_name_on_the_suppression_list_stops_the_archive_of_an_act_not_rebuilt(
    data: Path, tmp_path: Path, table: str
) -> None:
    nome = "Pessoa Fictícia Suprimida"
    folder = data / "processed" / AR
    row = {"ato_id": AR, "nome": nome}
    pq.write_table(
        pa.Table.from_pylist([row], schema=build.SCHEMAS[table]), folder / f"{table}.parquet"
    )
    (data / "overrides").mkdir()
    listed = data / "overrides" / "supressao.yaml"
    listed.write_text(f"nomes:\n  - nome: {nome}\n    atos: [{AR}]\n", encoding="utf-8")
    with pytest.raises(ExportError, match=f"still in 1 acts.*{AR}") as error:
        exportar(data, tmp_path / "dist", "0.1.0", com_pessoas=True, completo=False)
    assert "Suprimida" not in str(error.value)
    assert not (tmp_path / "dist").exists()


@pytest.mark.parametrize("table", ["candidatura", "cargo_publicado"])
def test_an_act_built_before_the_names_shown_stops_the_archive(
    data: Path, tmp_path: Path, table: str
) -> None:
    (data / "overrides").mkdir()
    (data / "overrides" / "supressao.yaml").write_text("nomes: []\n", encoding="utf-8")
    path = data / "processed" / AL / f"{table}.parquet"
    pq.write_table(pq.read_table(path).drop_columns(["nome_apresentado"]), path)
    with pytest.raises(ExportError, match=f"before the names shown.*{AL}"):
        exportar(data, tmp_path / "dist", "0.1.0", com_pessoas=True, completo=False)


def test_a_version_needs_every_act_and_every_table(data: Path, tmp_path: Path) -> None:
    out = tmp_path / "dist"
    with pytest.raises(ExportError, match=rf"{len(ATOS) - 2} acts are not built"):
        exportar(data, out, "0.1.0")
    for versao in ("1.0", "v1.0.0", "1.0.0/x", ""):
        with pytest.raises(ExportError, match="is not a version"):
            exportar(data, out, versao, completo=False)
    assert "eleicoes-pt-1.2.3-rc.1-resultados.zip" in exportar(
        data, out, "1.2.3-rc.1", completo=False
    )

    manifest = (data / "manifest.yaml").read_text()
    (data / "manifest.yaml").unlink()
    with pytest.raises(ExportError, match="manifest"):
        exportar(data, out, "0.1.0", completo=False)
    (data / "manifest.yaml").write_text(manifest)

    (data / "processed" / AR / "resultado_fonte.parquet").unlink()
    with pytest.raises(ExportError, match=f"{AR}: table resultado_fonte is missing"):
        exportar(data, out, "0.1.0", completo=False)
    table = pa.table({"ato_id": [AR], "outra": [1]})
    pq.write_table(table, data / "processed" / AR / "resultado_fonte.parquet")
    pq.write_table(table, data / "processed" / AR / "resultado.parquet")
    with pytest.raises(ExportError, match=f"{AR}: unexpected columns in resultado"):
        exportar(data, out, "0.1.0", completo=False)
    with pytest.raises(ExportError, match="no act is built"):
        exportar(tmp_path / "empty", out, "0.1.0")


def test_the_command_writes_a_version(
    data: Path, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    out = tmp_path / "dist"
    base = ["--data", str(data), "export", "--out", str(out), "--versao", "0.2.0"]
    assert cli.main(base) == 1  # not every act is built
    with caplog.at_level("INFO"):
        assert cli.main([*base, "--parcial"]) == 0
    assert (out / "eleicoes-pt-0.2.0-resultados.zip").is_file()
    assert "eleicoes-pt-0.2.0-resultados.zip" in caplog.text and "Fict" not in caplog.text
    assert cli.main([*base, "--parcial", "--com-pessoas"]) == 1  # no suppression list
    assert date(2021, 9, 26) == ATOS[AL].data
