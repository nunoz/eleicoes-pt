"""The boundaries of the maps: reading the CAOP, simplifying it and matching acts to it."""

from __future__ import annotations

import io
import json
import re
import sqlite3
import struct
import zipfile
from pathlib import Path

import numpy as np
import pytest
import shapely
from shapely.geometry import MultiPolygon, Polygon, box

from eleicoes_pt import catalogue, cli, geografia, manifest
from eleicoes_pt.fetch import ALLOWED_HOSTS
from eleicoes_pt.geografia import GeografiaError, Limite, Limites
from eleicoes_pt.model import ParseError

MEMBRO = "ArqAcores_GOcidental_CAOP2024.gpkg"
FIXTURE = Path(__file__).parent / "fixtures" / "caop" / MEMBRO


def _blob(forma: shapely.Geometry, srs: int) -> bytes:
    """Wrap a shape as a GeoPackage geometry with no envelope."""
    return b"GP" + bytes([0, 1]) + struct.pack("<i", srs) + shapely.to_wkb(forma)


def _gpkg(
    path: Path,
    quadro: str = "ram",
    srs: int = 5016,
    *,
    distritos: list[tuple[object, object, shapely.Geometry]] | None = None,
    concelhos: list[tuple[object, object, shapely.Geometry]] | None = None,
    freguesias: list[tuple[object, object, shapely.Geometry]] | None = None,
    sem: str | None = None,
) -> bytes:
    """Write a small GeoPackage file with the three layers and return its bytes."""
    layers = {
        "distrito": distritos if distritos is not None else [("31", "Ilha Um", box(0, 0, 20, 10))],
        "concelho": concelhos if concelhos is not None else [("3101", "Vila", box(0, 0, 20, 10))],
        "freguesia": freguesias
        if freguesias is not None
        else [("310101", "Leste", box(10, 0, 20, 10)), ("310102", "Oeste", box(0, 0, 10, 10))],
    }
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE gpkg_contents (table_name TEXT PRIMARY KEY, data_type TEXT)")
    for nivel, rows in layers.items():
        sufixo, codigo, nome, _ = geografia.CAMADAS[nivel]
        if sufixo == sem:
            continue
        tabela = f"{quadro}_{sufixo}"
        con.execute("INSERT INTO gpkg_contents VALUES (?, 'features')", (tabela,))
        con.execute(
            f'CREATE TABLE "{tabela}" (fid INTEGER PRIMARY KEY, geom BLOB, "{codigo}", "{nome}")'
        )
        insert = f'INSERT INTO "{tabela}" (geom, "{codigo}", "{nome}") VALUES (?, ?, ?)'  # noqa: S608
        con.executemany(insert, [(_blob(forma, srs), code, name) for code, name, forma in rows])
    con.commit()
    con.close()
    return path.read_bytes()


# --- Reading a file of the CAOP ---------------------------------------------------


def test_the_layers_of_a_real_file_are_read_with_codes_as_the_pipeline_writes_them() -> None:
    limites = geografia.ler(FIXTURE.read_bytes(), MEMBRO)
    por_nivel = {nivel: [l for l in limites if l.nivel == nivel] for nivel in geografia.CAMADAS}
    assert {nivel: len(rows) for nivel, rows in por_nivel.items()} == {
        "distrito": 2,
        "concelho": 3,
        "freguesia": 12,
    }
    assert {l.quadro for l in limites} == {"raa_oci"}
    assert sorted(l.codigo for l in por_nivel["distrito"]) == ["480000", "490000"]
    assert sorted(l.codigo for l in por_nivel["concelho"]) == ["480100", "480200", "490100"]
    assert all(len(l.codigo) == 6 and l.nome for l in limites)
    assert {l.nome for l in por_nivel["distrito"]} == {"Ilha das Flores", "Ilha do Corvo"}


def test_the_edition_is_read_from_the_name_of_the_file() -> None:
    assert geografia.edicao_do_membro(MEMBRO, "x") == "2024"
    assert geografia.edicao_do_membro("Continente_CAOP2025.gpkg", "x") == "2025"
    for name in ("Continente.gpkg", "../Continente_CAOP2025.gpkg", "Continente_CAOP2025.gpkg.exe"):
        with pytest.raises(ParseError, match="unexpected member"):
            geografia.edicao_do_membro(name, "x")


def test_a_file_that_is_not_a_geopackage_is_refused() -> None:
    with pytest.raises(ParseError, match="not a GeoPackage"):
        geografia.ler(b"PK\x03\x04 not a database", "x")
    with pytest.raises(ParseError, match="cannot be read"):
        geografia.ler(b"SQLite format 3\x00" + b"\x00" * 200, "x")


def test_a_file_without_the_three_layers_of_one_part_is_refused(tmp_path: Path) -> None:
    content = _gpkg(tmp_path / "a.gpkg", sem="freguesias")
    with pytest.raises(ParseError, match="layers of 0 parts"):
        geografia.ler(content, "x")


@pytest.mark.parametrize(
    ("layer", "message"),
    [
        ({"distritos": [("3", "Ilha", box(0, 0, 1, 1))]}, "unexpected code"),
        ({"distritos": [(31, "Ilha", box(0, 0, 1, 1))]}, "unexpected code"),
        ({"distritos": [("3a", "Ilha", box(0, 0, 1, 1))]}, "unexpected code"),
        ({"concelhos": [("3101", " ", box(0, 0, 1, 1))]}, "has no name"),
        ({"concelhos": [("3101", None, box(0, 0, 1, 1))]}, "has no name"),
        ({"concelhos": []}, "is empty"),
        (
            {"freguesias": [("310101", "A", box(0, 0, 1, 1)), ("310101", "B", box(1, 0, 2, 1))]},
            "a code repeats",
        ),
        ({"freguesias": [("310101", "A", shapely.Point(0, 0))]}, "not a valid polygon"),
        (
            {"freguesias": [("310101", "A", Polygon([(0, 0), (2, 2), (2, 0), (0, 2)]))]},
            "not a valid polygon",
        ),
    ],
)
def test_an_unexpected_row_stops_the_reading(
    tmp_path: Path, layer: dict[str, list[tuple[object, object, shapely.Geometry]]], message: str
) -> None:
    content = _gpkg(tmp_path / "a.gpkg", **layer)  # pyright: ignore[reportArgumentType]
    with pytest.raises(ParseError, match=message):
        geografia.ler(content, "x")


def test_the_coordinate_system_of_each_part_is_checked(tmp_path: Path) -> None:
    content = _gpkg(tmp_path / "a.gpkg", "ram", 3763)
    with pytest.raises(ParseError, match="coordinate system"):
        geografia.ler(content, "x")


def test_a_geometry_outside_the_geopackage_layout_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "a.gpkg"
    _gpkg(path)
    con = sqlite3.connect(path)
    con.execute("UPDATE ram_distritos SET geom = ?", (shapely.to_wkb(box(0, 0, 1, 1)),))
    con.commit()
    con.close()
    with pytest.raises(ParseError, match="GeoPackage layout"):
        geografia.ler(path.read_bytes(), "x")


def test_a_view_or_a_broken_list_standing_for_a_layer_is_not_read(tmp_path: Path) -> None:
    path = tmp_path / "a.gpkg"
    _gpkg(path)
    con = sqlite3.connect(path)
    con.execute("ALTER TABLE ram_distritos RENAME TO guardada")
    # a view that would never end, under the name of a layer
    con.execute(
        "CREATE VIEW ram_distritos AS WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i + 1 FROM n)"
        " SELECT '31' AS dt, 'Ilha' AS distrito, zeroblob(8) AS geom FROM n"
    )
    con.commit()
    con.close()
    with pytest.raises(ParseError, match="layers of 0 parts"):
        geografia.ler(path.read_bytes(), "x")

    other = tmp_path / "b.gpkg"
    _gpkg(other)
    con = sqlite3.connect(other)
    con.execute("ALTER TABLE gpkg_contents RENAME COLUMN table_name TO outra")
    con.commit()
    con.close()
    with pytest.raises(ParseError, match="list of layers cannot be read"):
        geografia.ler(other.read_bytes(), "x")

    third = tmp_path / "c.gpkg"
    _gpkg(third)
    con = sqlite3.connect(third)
    con.execute("ALTER TABLE gpkg_contents RENAME TO guardada")
    con.execute("CREATE VIEW gpkg_contents AS SELECT * FROM guardada")
    con.commit()
    con.close()
    with pytest.raises(ParseError, match="not a table"):
        geografia.ler(third.read_bytes(), "x")


def test_a_reading_that_asks_for_too_much_work_is_stopped(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    content = _gpkg(tmp_path / "a.gpkg")
    assert len(geografia.ler(content, "x")) == 4
    monkeypatch.setattr(geografia, "MAX_FORMA", 95)  # smaller than any shape
    with pytest.raises(ParseError, match="not as expected"):
        geografia.ler(content, "x")


def test_alphanumeric_codes_are_kept_as_text(tmp_path: Path) -> None:
    content = _gpkg(
        tmp_path / "a.gpkg",
        freguesias=[
            ("3101AA", "Leste", box(10, 0, 20, 10)),
            ("310102", "Oeste", box(0, 0, 10, 10)),
        ],
    )
    assert {l.codigo for l in geografia.ler(content, "x") if l.nivel == "freguesia"} == {
        "3101AA",
        "310102",
    }


def _area(anel: str) -> float:
    """Return the signed area of one ring of a path: a start and steps from it."""
    start, steps = anel.rstrip("z").split("l")
    x, y = (int(v) for v in start.split(","))
    points = [(x, y)]
    for step in steps.split(" "):
        dx, dy = (int(v) for v in step.split(","))
        x, y = x + dx, y + dy
        points.append((x, y))
    pairs = zip(points, [*points[1:], points[0]], strict=True)
    return sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in pairs) / 2


# --- Simplifying and drawing ---------------------------------------------------------


def test_neighbours_keep_their_shared_border_after_simplification() -> None:
    limites = geografia.ler(FIXTURE.read_bytes(), MEMBRO)
    simples = geografia.simplificar(limites)
    for nivel in geografia.CAMADAS:
        before = [l.forma for l in limites if l.nivel == nivel]
        after = np.array([l.forma for l in simples if l.nivel == nivel], dtype=object)
        assert bool(shapely.coverage_is_valid(after).all())
        assert bool(shapely.is_valid(after).all())
        assert shapely.get_num_coordinates(after).sum() * 4 < sum(
            shapely.get_num_coordinates(b) for b in before
        )
    assert [(l.codigo, l.nome) for l in simples] != []
    assert {(l.codigo, l.nome) for l in simples} == {(l.codigo, l.nome) for l in limites}


def test_a_layer_with_overlaps_is_not_simplified() -> None:
    limites = [
        Limite("310101", "A", "freguesia", "ram", box(0, 0, 10, 10)),
        Limite("310102", "B", "freguesia", "ram", box(5, 0, 15, 10)),
    ]
    with pytest.raises(GeografiaError, match="gaps or overlaps"):
        geografia.simplificar(limites)


def test_a_part_far_from_the_main_one_is_left_out() -> None:
    far = MultiPolygon(
        [box(0, 0, 1000, 1000), box(200_000, 0, 200_010, 10), box(1500, 0, 1600, 10)]
    )
    (limite,) = geografia.simplificar([Limite("310300", "Longe", "concelho", "ram", far)])
    assert [round(part.bounds[0]) for part in shapely.get_parts(limite.forma)] == [0, 1500]


def test_a_shape_is_written_as_whole_steps_with_y_downwards() -> None:
    text, caixa = geografia.caminho(box(0, 0, 10.4, 20.6), 100, -5)
    assert caixa == [100, -16, 110, 5]
    assert text.startswith("M") and text.endswith("z")
    assert re.fullmatch(r"[-0-9Mlz, ]+", text)
    # four corners: a start and three steps, the closing one left to z
    assert len(re.findall(r"-?\d+,-?\d+", text)) == 4
    # a hole wound like its outer ring, as some shapes of the source are: it must stay a hole
    outer = list(box(0, 0, 100, 100).exterior.coords)
    inner = list(box(40, 40, 60, 60).exterior.coords)
    for rings in (
        (outer, inner),
        (outer, inner[::-1]),
        (outer[::-1], inner),
        (outer[::-1], inner[::-1]),
    ):
        path = geografia.caminho(Polygon(rings[0], [rings[1]]), 0, 0)[0]
        areas = [_area(ring) for ring in path.split("M")[1:]]
        assert len(areas) == 2 and areas[0] * areas[1] < 0, path
        assert sorted(abs(area) for area in areas) == [400, 10_000]
    with pytest.raises(GeografiaError, match="no shape left"):
        geografia.caminho(box(0, 0, 0.2, 0.2), 0, 0)


def test_the_islands_go_in_a_column_beside_the_mainland() -> None:
    limites = [
        Limite("010000", "A", "distrito", "cont", box(0, 0, 100_000, 500_000)),
        Limite("480000", "B", "distrito", "raa_oci", box(900_000, 4_000_000, 950_000, 4_050_000)),
        Limite("310000", "C", "distrito", "ram", box(300_000, 3_600_000, 360_000, 3_620_000)),
    ]
    offsets = geografia.dispor(limites)
    assert offsets["cont"] == (0.0, 0.0)
    placed = {
        l.quadro: shapely.affinity.translate(l.forma, *offsets[l.quadro]).bounds for l in limites
    }
    # each island frame ends a margin to the left of the mainland, one under the other
    assert placed["raa_oci"][2] == placed["ram"][2] == -geografia.MARGEM
    assert placed["raa_oci"][3] == 500_000
    assert placed["ram"][3] == placed["raa_oci"][1] - geografia.MARGEM


def test_the_central_and_eastern_islands_are_placed_as_two_groups() -> None:
    limites = [
        Limite("010000", "A", "distrito", "cont", box(0, 0, 100_000, 500_000)),
        Limite("410000", "B", "distrito", "raa_cen_ori", box(660_000, 0, 680_000, 10_000)),
        Limite("420000", "C", "distrito", "raa_cen_ori", box(600_000, 60_000, 660_000, 90_000)),
        Limite("430000", "D", "distrito", "raa_cen_ori", box(470_000, 180_000, 500_000, 200_000)),
        Limite("470000", "E", "distrito", "raa_cen_ori", box(340_000, 170_000, 360_000, 190_000)),
    ]
    offsets = geografia.dispor(limites)
    assert set(offsets) == {"cont", "raa_cen", "raa_ori"}
    placed = {
        l.codigo: shapely.affinity.translate(l.forma, *offsets[geografia.grupo(l)]).bounds
        for l in limites
    }
    # both end at the edge of the column, the eastern group under the central one
    assert placed["430000"][2] == placed["410000"][2] == -geografia.MARGEM
    assert placed["420000"][3] == placed["470000"][1] - geografia.MARGEM
    # inside a group the islands keep their distances
    assert placed["430000"][0] - placed["470000"][2] == 470_000 - 360_000
    assert placed["420000"][1] - placed["410000"][3] == 60_000 - 10_000


def test_an_island_of_no_known_group_is_refused() -> None:
    with pytest.raises(GeografiaError, match="490000: an island of no known group"):
        geografia.dispor([Limite("490000", "A", "distrito", "raa_cen_ori", box(0, 0, 1, 1))])


def test_the_documents_of_an_edition_hold_each_level_and_the_region() -> None:
    documents = geografia.construir([(MEMBRO, FIXTURE.read_bytes())], "2024")
    assert sorted(documents) == ["base", "concelho", "freguesia-48", "freguesia-49", "indice"]
    assert all(document["edicao"] == "2024" for document in documents.values())
    base = documents["base"]["limites"]
    assert isinstance(base, dict)
    assert sorted(base) == ["480000", "490000", "PT-20"]
    assert base["PT-20"][0] is None  # put together here: no name of the source
    assert base["PT-20"][2] == base["480000"][2] + base["490000"][2]
    index = documents["indice"]["territorios"]
    assert isinstance(index, dict)
    assert index["PT-20"] == [None, "regiao"]
    assert index["490100"] == ["Corvo", "concelho"]
    assert len(index) == 2 + 3 + 12 + 1
    for name, document in documents.items():
        if name == "indice":
            continue
        shapes = document["limites"]
        assert isinstance(shapes, dict)
        for nome, caixa, text in shapes.values():
            assert nome is None or isinstance(nome, str)
            assert len(caixa) == 4 and all(isinstance(v, int) for v in caixa)
            assert caixa[0] < caixa[2] and caixa[1] < caixa[3]
            assert re.fullmatch(r"[-0-9Mlz, ]+", text)


def test_a_file_of_another_edition_or_a_part_given_twice_is_refused(tmp_path: Path) -> None:
    content = FIXTURE.read_bytes()
    with pytest.raises(ParseError, match="not the 2025 edition"):
        geografia.construir([(MEMBRO, content)], "2025")
    with pytest.raises(GeografiaError, match="same part of the country"):
        geografia.construir([(MEMBRO, content), ("Outro_CAOP2024.gpkg", content)], "2024")
    with pytest.raises(GeografiaError, match="comes twice"):
        geografia.construir([(MEMBRO, content), (MEMBRO, content)], "2024")
    with pytest.raises(GeografiaError, match="no file"):
        geografia.construir([], "2024")


# --- Which edition draws an act ----------------------------------------------------------


def _limites(**edicoes: geografia.Indice) -> Limites:
    return Limites({name.removeprefix("e"): index for name, index in edicoes.items()}, frozenset())


LISBOA = {
    "110000": ("Lisboa", "distrito"),
    "110600": ("Lisboa", "concelho"),
    "111400": ("Vila Franca de Xira", "concelho"),
    "110601": ("Ajuda", "freguesia"),
    "110602": ("Alcântara", "freguesia"),
    "PT-20": (None, "regiao"),
}


def test_a_group_is_drawn_only_when_codes_and_names_are_those_of_the_edition() -> None:
    limites = _limites(e2024=LISBOA)
    act = [
        ("110000", "LISBOA", "distrito"),
        ("110600", "Lisboa", "concelho"),
        ("111400", "Vila Franca de Xira", "concelho"),
        ("110601", "Ajuda", "freguesia"),
        ("110602", "Alcantara", "freguesia"),
        ("PT-20", "Região Autónoma dos Açores", "regiao"),
        ("SG-E800000", "Europa", "continente"),
    ]
    assert geografia.casar(act, 2021, limites) == {
        "base": {"11": "2024", "PT-20": "2024"},
        "concelho": {"11": "2024"},
        "freguesia": {"11": "2024"},
    }
    # one territory fewer, one more, or one under another name: the whole group is left out
    fewer = [row for row in act if row[0] != "111400"]
    assert "concelho" not in geografia.casar(fewer, 2021, limites)
    more = [*act, ("110603", "Nova", "freguesia")]
    assert "freguesia" not in geografia.casar(more, 2021, limites)
    renamed = [("110601", "Belém", "freguesia") if row[0] == "110601" else row for row in act]
    assert "freguesia" not in geografia.casar(renamed, 2021, limites)
    assert geografia.casar([("990000", "Lisboa", "distrito")], 2021, limites) == {}


def test_an_island_is_read_from_the_layer_of_districts() -> None:
    limites = _limites(e2024={"490000": ("Ilha do Corvo", "distrito")})
    assert geografia.casar([("490000", "Ilha do Corvo", "ilha")], 2024, limites) == {
        "base": {"49": "2024"}
    }


def test_the_edition_not_older_than_the_act_is_tried_first() -> None:
    old = {"110601": ("Ajuda", "freguesia"), "120101": ("Alter", "freguesia")}
    new = {
        "110601": ("Ajuda", "freguesia"),
        "110699": ("Nova", "freguesia"),
        "120101": ("Alter", "freguesia"),
    }
    limites = _limites(e2024=old, e2025=new)
    act = [("110601", "Ajuda", "freguesia"), ("120101", "Alter", "freguesia")]
    # district 12 is the same in both; district 11 only in the older edition
    assert geografia.casar(act, 2025, limites) == {"freguesia": {"11": "2024", "12": "2025"}}
    assert geografia.casar(act, 2021, limites) == {"freguesia": {"11": "2024", "12": "2024"}}
    assert geografia.casar(act, 2030, limites) == {"freguesia": {"11": "2024", "12": "2025"}}


def test_a_name_written_differently_needs_a_reviewed_equivalence(tmp_path: Path) -> None:
    indices = {"2024": {"440000": ("Ilha da Graciosa", "distrito")}}
    act = [("440000", "Ilha Graciosa", "ilha")]
    assert geografia.casar(act, 2024, Limites(indices, frozenset())) == {}
    path = tmp_path / "limites.yaml"
    entry = {
        "codigo": "440000",
        "nome_no_ato": "Ilha Graciosa",
        "nome_na_caop": "Ilha da Graciosa",
        "motivo": "the article",
        "evidencia": "one concelho",
    }

    def write(*entries: object) -> None:
        path.write_text(json.dumps({"nomes_equivalentes": list(entries)}), encoding="utf-8")

    write(entry)
    limites = Limites(indices, geografia.ler_equivalencias(path, indices))
    assert geografia.casar(act, 2024, limites) == {"base": {"44": "2024"}}
    # the equivalence is of that code only
    assert not limites.mesmo_nome("450000", "Ilha Graciosa", "Ilha da Graciosa")

    for bad, message in (
        ({**entry, "nome_na_caop": "Graciosa"}, "no edition gives"),
        ({**entry, "codigo": "450000"}, "no edition gives"),
        ({**entry, "nome_no_ato": "ILHA DA GRACIOSA"}, "not needed"),
        ({**entry, "motivo": " "}, "not empty"),
        ({k: v for k, v in entry.items() if k != "evidencia"}, "expected the fields"),
        ({**entry, "valor": "1"}, "expected the fields"),
    ):
        write(bad)
        with pytest.raises(GeografiaError, match=message):
            geografia.ler_equivalencias(path, indices)
    write(entry, entry)
    with pytest.raises(GeografiaError, match="given twice"):
        geografia.ler_equivalencias(path, indices)
    path.write_text("outra_coisa: []\n", encoding="utf-8")
    with pytest.raises(GeografiaError, match="nomes_equivalentes"):
        geografia.ler_equivalencias(path, indices)
    assert geografia.ler_equivalencias(tmp_path / "missing.yaml", indices) == frozenset()


def test_the_tracked_equivalences_are_well_formed() -> None:
    path = Path(__file__).parent.parent / "data" / "overrides" / "limites.yaml"
    entries = json.loads(json.dumps(__import__("yaml").safe_load(path.read_text(encoding="utf-8"))))
    codes = [entry["codigo"] for entry in entries["nomes_equivalentes"]]
    assert codes == sorted(set(codes), key=codes.index) and all(len(code) == 6 for code in codes)
    indices = {
        "2024": {e["codigo"]: (e["nome_na_caop"], "x") for e in entries["nomes_equivalentes"]}
    }
    assert len(geografia.ler_equivalencias(path, indices)) == len(codes)


# --- The command -------------------------------------------------------------------------


def test_the_catalogue_names_the_six_archives_of_two_editions_on_allowed_hosts() -> None:
    items = catalogue.files_for(catalogue.GEOGRAFIA)
    assert [item.role for item in items] == ["caop-2024"] * 3 + ["caop-2025"] * 3
    assert {item.source for item in items} == {"DGT"}
    assert all(
        item.path.startswith("dgt/caop/") and item.url.endswith("-gpkg.zip") for item in items
    )
    hosts = {item.url.split("/")[2] for item in items}
    assert hosts == {"www.dgterritorio.gov.pt", "geo2.dgterritorio.gov.pt"}
    assert hosts <= set(ALLOWED_HOSTS)
    assert sorted(geografia.edicoes()) == ["2024", "2025"]


def _projeto(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, partes: int = 1) -> Path:
    """Lay out a data folder with the archive of the fixture as the whole of an edition."""
    data = tmp_path / "data"
    items = [
        catalogue.SourceFile(
            catalogue.GEOGRAFIA, "caop-2024", f"https://x.invalid/{n}.zip", f"dgt/{n}.zip", "DGT"
        )
        for n in range(partes)
    ]
    monkeypatch.setattr(geografia, "edicoes", lambda: {"2024": items})
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(MEMBRO, FIXTURE.read_bytes())
    target = data / "raw" / items[0].path
    target.parent.mkdir(parents=True)
    target.write_bytes(buffer.getvalue())
    entry = manifest.Entry(
        items[0].path,
        items[0].url,
        "2026-12-25",
        target.stat().st_size,
        manifest.sha256_of(target),
        "DGT",
    )
    manifest.save(data / "manifest.yaml", {entry.path: entry})
    return data


def test_the_command_builds_the_boundaries_and_reports_what_the_acts_can_draw(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import pyarrow as pa
    import pyarrow.parquet as pq

    data = _projeto(tmp_path, monkeypatch)
    act = data / "processed" / "alraa-2024-02-04"
    act.mkdir(parents=True)
    rows = [
        {"territorio_id": "PT-20", "nome": "Região Autónoma dos Açores", "nivel": "regiao"},
        {"territorio_id": "490000", "nome": "Ilha do Corvo", "nivel": "ilha"},
        {"territorio_id": "490100", "nome": "Corvo", "nivel": "concelho"},
        {"territorio_id": "480100", "nome": "Lajes", "nivel": "concelho"},
        {"territorio_id": "420000", "nome": "Ilha de São Miguel", "nivel": "ilha"},
    ]
    pq.write_table(pa.Table.from_pylist(rows), act / "territorio.parquet")
    report = tmp_path / "docs" / "mapas.md"
    assert cli.run_geo(data, report) == 0
    folder = data / "processed" / geografia.PASTA / "2024"
    assert sorted(path.stem for path in folder.glob("*.json")) == [
        "base",
        "concelho",
        "freguesia-48",
        "freguesia-49",
        "indice",
    ]
    limites = geografia.ler_limites(data)
    assert limites is not None and len(limites.indices["2024"]) == 18
    assert geografia.cobertura(data, limites) == [
        ("alraa-2024-02-04", "base", 3, {"2024": 2}),
        ("alraa-2024-02-04", "concelho", 2, {"2024": 1}),
    ]
    text = report.read_text(encoding="utf-8")
    assert "| CAOP 2024 | 18 |" in text
    assert "| alraa-2024-02-04 | distritos, ilhas e regiões | 3 | 2 | 1 |" in text
    assert "| alraa-2024-02-04 | concelhos | 2 | 1 | 1 |" in text
    # a second run replaces what the folder had
    (folder / "freguesia-99.json").write_text("{}", encoding="utf-8")
    assert cli.run_geo(data) == 0
    assert not (folder / "freguesia-99.json").exists()


def test_an_edition_with_an_archive_missing_or_changed_is_not_built(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = _projeto(tmp_path, monkeypatch, partes=3)
    with pytest.raises(GeografiaError, match="1 of 3 archives"):
        geografia.construir_tudo(data)
    assert cli.run_geo(data) == 1

    data = _projeto(tmp_path / "b", monkeypatch)
    (data / "raw" / "dgt" / "0.zip").write_bytes(b"other bytes")
    assert cli.run_geo(data) == 1
    assert not (data / "processed").exists()

    data = _projeto(tmp_path / "c", monkeypatch)
    (data / "raw" / "dgt" / "0.zip").unlink()
    with pytest.raises(GeografiaError, match="no archive of the CAOP"):
        geografia.construir_tudo(data)
    assert geografia.ler_limites(data) is None


def test_an_accepted_name_that_the_acts_no_longer_have_stops_the_command(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import pyarrow as pa
    import pyarrow.parquet as pq

    data = _projeto(tmp_path, monkeypatch)
    (data / "overrides").mkdir()
    entry = {
        "codigo": "490000",
        "nome_no_ato": "Corvo (ilha)",
        "nome_na_caop": "Ilha do Corvo",
        "motivo": "another way of writing it",
        "evidencia": "one concelho",
    }
    (data / "overrides" / "limites.yaml").write_text(
        json.dumps({"nomes_equivalentes": [entry]}), encoding="utf-8"
    )
    # no built act has the code: the entry cannot be judged
    assert cli.run_geo(data) == 0
    act = data / "processed" / "alraa-2024-02-04"
    act.mkdir(parents=True)

    def build(nome: str) -> None:
        rows = [{"territorio_id": "490000", "nome": nome, "nivel": "ilha"}]
        pq.write_table(pa.Table.from_pylist(rows), act / "territorio.parquet")

    build("Corvo (ilha)")
    assert cli.run_geo(data) == 0
    limites = geografia.ler_limites(data)
    assert limites is not None and geografia.equivalencias_sem_uso(data, limites) == []
    build("Ilha do Corvo")  # the act now writes it as the CAOP does
    assert geografia.equivalencias_sem_uso(data, limites) == ["490000"]
    assert cli.run_geo(data) == 1


def test_an_index_that_is_not_one_is_refused(tmp_path: Path) -> None:
    folder = tmp_path / "processed" / geografia.PASTA / "2024"
    folder.mkdir(parents=True)
    (folder / "indice.json").write_text('{"edicao": "2023", "territorios": {}}', encoding="utf-8")
    with pytest.raises(GeografiaError, match="not an index"):
        geografia.ler_indices(tmp_path)
    # a folder of an edition the catalogue does not have is not drawn from
    other = tmp_path / "b" / "processed" / geografia.PASTA / "1999"
    other.mkdir(parents=True)
    (other / "indice.json").write_text('{"edicao": "1999", "territorios": {}}', encoding="utf-8")
    with pytest.raises(GeografiaError, match="not an edition of the catalogue"):
        geografia.ler_indices(tmp_path / "b")
