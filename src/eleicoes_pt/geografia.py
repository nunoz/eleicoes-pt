"""Boundaries for the maps of the site, from the official administrative map.

The Direção-Geral do Território publishes each edition of the Carta
Administrativa Oficial de Portugal (CAOP) as GeoPackage files, one or two for
each part of the country: the mainland, the Azores (the western group apart
from the others) and Madeira. Each file has a layer of districts or islands,
one of municipalities and one of parishes, with the INE code and the name of
every territory. The parts are in different plane coordinate systems, so each
is kept as a frame of its own.

What this module does to the source, and nothing else:

* reads the three layers and keeps code, name and shape (ADR 0017);
* simplifies each layer as a whole, so that neighbours keep sharing the same
  border and no gap or overlap appears between them;
* leaves out the parts of a territory that lie far from its main part (the
  Selvagens, 280 km from the parish they belong to), which would shrink every
  map that shows it;
* lays the frames out on one sheet, the islands in a column beside the
  mainland, all at the same scale, and writes each shape as the text of an SVG
  path in whole metres.

Identifiers follow the rest of the pipeline: the INE code padded with zeros to
six characters. The two autonomous regions, which the CAOP does not draw, are
the islands of their files put together under the project's ``PT-20`` and
``PT-30``; they carry no name of the source.

A file that does not have the expected layers, columns, coordinate system or
edition stops the reading: nothing is guessed.

An act is drawn with an edition only where the two agree (``casar``): within a
district or island, the act and the edition must have the same codes at a
level, each with the same name. A code alone is never enough, because codes
change hands over the years. A name the two sources write differently is
accepted only when ``data/overrides/limites.yaml`` says so, with the reason.
"""

from __future__ import annotations

import json
import re
import sqlite3
import struct
import unicodedata
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
import shapely
import yaml
from shapely.geometry import MultiPolygon
from shapely.geometry.base import BaseGeometry

from eleicoes_pt import catalogue, manifest
from eleicoes_pt.arquivo import membros
from eleicoes_pt.model import ParseError, curto

PASTA = "_geografia"
INDICE = "indice"
# The layers read, by the level the pipeline gives them: suffix of the table,
# column of the code, column of the name, length of the code.
CAMADAS: dict[str, tuple[str, str, str, int]] = {
    "distrito": ("distritos", "dt", "distrito", 2),
    "concelho": ("municipios", "dtmn", "municipio", 4),
    "freguesia": ("freguesias", "dtmnfr", "freguesia", 6),
}
# The frames, with the coordinate system each must be in
# and the region its islands make up.
QUADROS: dict[str, tuple[int, str | None]] = {
    "cont": (3763, None),  # ETRS89 / PT-TM06
    "raa_oci": (5014, "PT-20"),  # PTRA08 / UTM 25N
    "raa_cen_ori": (5015, "PT-20"),  # PTRA08 / UTM 26N
    "ram": (5016, "PT-30"),  # PTRA08 / UTM 28N
}
# The groups the territories are placed by on the sheet, in the order they are laid out: the
# frames, with the one of the central and eastern islands of the Azores split by the code the
# CAOP gives each island (docs/adr/0038).
CENTRAL_E_ORIENTAL = "raa_cen_ori"
GRUPO_DA_ILHA = {
    "41": "raa_ori",  # Santa Maria
    "42": "raa_ori",  # São Miguel
    "43": "raa_cen",  # Terceira
    "44": "raa_cen",  # Graciosa
    "45": "raa_cen",  # São Jorge
    "46": "raa_cen",  # Pico
    "47": "raa_cen",  # Faial
}
GRUPOS = ("cont", "raa_oci", "raa_cen", "raa_ori", "ram")
# How far a vertex may move, in metres: finer where the territories are smaller.
TOLERANCIA = {"distrito": 300.0, "concelho": 150.0, "freguesia": 50.0}
LONGE = 50_000.0  # metres from the main part beyond which a part is not drawn
MARGEM = 25_000.0  # metres between groups on the sheet
MAX_FICHEIRO = 250_000_000  # bytes of one GeoPackage file, unpacked (the largest has 188 MB)
MAX_FORMA = 64_000_000  # bytes of one value of a row: the largest shape has a few MB
MAX_PASSOS = 2_000  # millions of steps of the database engine for one file
_SO_TABELAS = (
    "SELECT name FROM sqlite_master WHERE type = 'table' AND sql NOT LIKE 'CREATE VIRTUAL%'"
)
_CODIGO = re.compile(r"[0-9A-Z]+")
_MEMBRO = re.compile(r"[A-Za-z_]+_CAOP(\d{4})\.gpkg")
_SQLITE = b"SQLite format 3\x00"
# Bytes of the envelope that may precede the shape in a GeoPackage geometry, by its indicator.
_ENVELOPE = {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}
_POLIGONOS = {3, 6}  # polygon and multipolygon, as shapely numbers them
# The levels of an act that are drawn, with the level of the edition each is read from
# and the document of shapes it is in.
BASE = "base"
NIVEL_DA_CAOP = {
    "distrito": "distrito",
    "ilha": "distrito",
    "concelho": "concelho",
    "freguesia": "freguesia",
}
CAMADA_DO_NIVEL = {"distrito": BASE, "concelho": "concelho", "freguesia": "freguesia"}
REGIAO = "regiao"
_EQUIVALENCIA = ("codigo", "nome_no_ato", "nome_na_caop", "motivo", "evidencia")

Indice = Mapping[str, tuple[str | None, str]]  # code -> (name, level)


class GeografiaError(RuntimeError):
    """The boundaries cannot be built from the files at hand."""


@dataclass(frozen=True, slots=True)
class Limite:
    """One territory of an edition: who it is, where it is and its shape."""

    codigo: str  # the identifier the pipeline uses
    nome: str | None  # as the source writes it; None for a region put together here
    nivel: str
    quadro: str
    forma: BaseGeometry


def edicao_do_membro(nome: str, origem: str) -> str:
    """Return the edition a GeoPackage file says it is, by its name."""
    match = _MEMBRO.fullmatch(nome)
    if match is None:
        raise ParseError(f"{origem}: unexpected member {curto(nome)}")
    return match.group(1)


def _forma(blob: object, origem: str) -> bytes:
    """Return the shape of a GeoPackage geometry as well-known binary."""
    if not isinstance(blob, bytes) or len(blob) < 8 or blob[:2] != b"GP":
        raise ParseError(f"{origem}: a geometry is not in the GeoPackage layout")
    flags = blob[3]
    if flags & 0b0011_0000:  # empty or extended geometry
        raise ParseError(f"{origem}: an empty or extended geometry")
    envelope = _ENVELOPE.get((flags >> 1) & 0b111)
    if envelope is None:
        raise ParseError(f"{origem}: unknown envelope in a geometry")
    return blob[8 + envelope :]


def _sistema(blob: bytes) -> int:
    order = "<" if blob[3] & 1 else ">"
    (srs,) = struct.unpack(f"{order}i", blob[4:8])
    return int(srs)


def _abrir(conteudo: bytes, origem: str) -> sqlite3.Connection:
    if not conteudo.startswith(_SQLITE):
        raise ParseError(f"{origem}: not a GeoPackage file")
    con = sqlite3.connect(":memory:")
    budget = [MAX_PASSOS]

    def spent() -> int:
        """Stop a statement once the reading has done more work than any real file needs."""
        budget[0] -= 1
        return int(budget[0] < 0)

    try:
        con.deserialize(conteudo)
        con.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, MAX_FORMA)
        con.set_progress_handler(spent, 1_000_000)
        con.execute("PRAGMA trusted_schema = OFF")
        con.execute("PRAGMA query_only = ON")
        con.execute("SELECT count(*) FROM gpkg_contents").fetchone()
    except sqlite3.Error as error:
        con.close()
        raise ParseError(f"{origem}: cannot be read as a GeoPackage file") from error
    return con


def _tabelas(con: sqlite3.Connection, origem: str) -> set[str]:
    """Return the layers the file lists that are plain tables.

    A view or a virtual table under the name of a layer could run any query
    when read, so only what the file stores as a table counts.
    """
    try:
        real = {str(row[0]) for row in con.execute(_SO_TABELAS)}
        listed = {str(row[0]) for row in con.execute("SELECT table_name FROM gpkg_contents")}
    except sqlite3.Error as error:
        raise ParseError(f"{origem}: the list of layers cannot be read") from error
    if "gpkg_contents" not in real:
        raise ParseError(f"{origem}: the list of layers is not a table")
    return listed & real


def _codigo(value: object, tamanho: int, origem: str) -> str:
    text = value if isinstance(value, str) else ""
    if len(text) != tamanho or not _CODIGO.fullmatch(text):
        raise ParseError(f"{origem}: unexpected code {curto(value)}")
    return text.ljust(6, "0")


def _camada(
    con: sqlite3.Connection, quadro: str, nivel: str, origem: str
) -> tuple[list[str], list[str], list[bytes]]:
    sufixo, coluna_codigo, coluna_nome, tamanho = CAMADAS[nivel]
    tabela = f"{quadro}_{sufixo}"
    try:
        # the names of the table and of the columns are ours, never text of the file
        rows = con.execute(f'SELECT "{coluna_codigo}", "{coluna_nome}", geom FROM "{tabela}"')  # noqa: S608
        found = rows.fetchall()
    except sqlite3.Error as error:
        raise ParseError(f"{origem}: the layer {tabela} is not as expected") from error
    if not found:
        raise ParseError(f"{origem}: the layer {tabela} is empty")
    codigos: list[str] = []
    nomes: list[str] = []
    formas: list[bytes] = []
    for codigo, nome, blob in found:
        if not isinstance(nome, str) or not nome.strip():
            raise ParseError(f"{origem}: a territory of {tabela} has no name")
        shape = _forma(blob, f"{origem}: {tabela}")
        if _sistema(blob) != QUADROS[quadro][0]:
            raise ParseError(f"{origem}: {tabela} is not in the coordinate system expected")
        codigos.append(_codigo(codigo, tamanho, f"{origem}: {tabela}"))
        nomes.append(nome.strip())
        formas.append(shape)
    if len(set(codigos)) != len(codigos):
        raise ParseError(f"{origem}: a code repeats in {tabela}")
    return codigos, nomes, formas


def ler(conteudo: bytes, origem: str) -> list[Limite]:
    """Read the territories of one GeoPackage file of the CAOP, at the three levels.

    The frame is the one whose layers the file has; a file with the layers of
    none, or of more than one, is not a file of the CAOP as this module knows it.
    """
    con = _abrir(conteudo, origem)
    try:
        tabelas = _tabelas(con, origem)
        quadros = [
            quadro
            for quadro in QUADROS
            if all(f"{quadro}_{sufixo}" in tabelas for sufixo, *_ in CAMADAS.values())
        ]
        if len(quadros) != 1:
            raise ParseError(f"{origem}: the layers of {len(quadros)} parts of the country")
        (quadro,) = quadros
        found: list[Limite] = []
        for nivel in CAMADAS:
            codigos, nomes, formas = _camada(con, quadro, nivel, origem)
            try:
                shapes = shapely.from_wkb(formas)
            except shapely.errors.ShapelyError as error:
                raise ParseError(f"{origem}: a shape of {quadro} cannot be read") from error
            kinds = set(shapely.get_type_id(shapes).tolist())
            if not kinds <= _POLIGONOS or not bool(shapely.is_valid(shapes).all()):
                raise ParseError(f"{origem}: a shape of {quadro} is not a valid polygon")
            found.extend(
                Limite(codigo, nome, nivel, quadro, shape)
                for codigo, nome, shape in zip(codigos, nomes, shapes, strict=True)
            )
    finally:
        con.close()
    return found


def _sem_partes_longe(forma: BaseGeometry) -> BaseGeometry:
    """Return a shape without the parts that lie far from its largest part."""
    parts = shapely.get_parts(forma)
    if len(parts) < 2:
        return forma
    main = parts[int(np.argmax(shapely.area(parts)))]
    near = parts[shapely.distance(parts, main) <= LONGE]
    return forma if len(near) == len(parts) else MultiPolygon(list(near))


def simplificar(limites: Sequence[Limite]) -> list[Limite]:
    """Simplify the territories of each level and frame together, borders kept shared."""
    groups: dict[tuple[str, str], list[Limite]] = defaultdict(list)
    for limite in limites:
        groups[limite.nivel, limite.quadro].append(limite)
    found: list[Limite] = []
    for (nivel, quadro), group in groups.items():
        shapes = np.array([limite.forma for limite in group], dtype=object)
        if not bool(shapely.coverage_is_valid(shapes).all()):
            raise GeografiaError(f"{quadro}: the {nivel} layer has gaps or overlaps")
        simple = shapely.coverage_simplify(shapes, TOLERANCIA[nivel])
        for limite, shape in zip(group, simple, strict=True):
            if shapely.is_empty(shape):
                raise GeografiaError(f"{limite.codigo}: nothing left after simplification")
            found.append(
                Limite(limite.codigo, limite.nome, nivel, quadro, _sem_partes_longe(shape))
            )
    return found


def grupo(limite: Limite) -> str:
    """Return the group a territory is placed with on the sheet.

    A frame is one group, except the one that holds the central and the
    eastern islands of the Azores, which have 150 km of sea between them.
    """
    if limite.quadro != CENTRAL_E_ORIENTAL:
        return limite.quadro
    found = GRUPO_DA_ILHA.get(limite.codigo[:2])
    if found is None:
        raise GeografiaError(f"{limite.codigo}: an island of no known group")
    return found


def dispor(limites: Iterable[Limite]) -> dict[str, tuple[float, float]]:
    """Return, by group, what to add to its coordinates to place it on the sheet.

    The mainland stays where it is. The groups of islands go in a column to its
    left, from the top, each against the right edge of the column.
    """
    shapes: dict[str, list[BaseGeometry]] = defaultdict(list)
    for limite in limites:
        shapes[grupo(limite)].append(limite.forma)
    boxes: dict[str, np.ndarray] = {
        name: shapely.total_bounds(np.array(shapes[name], dtype=object))
        for name in GRUPOS
        if name in shapes
    }
    offsets: dict[str, tuple[float, float]] = {}
    main = boxes.get("cont")
    edge = float(main[0]) - MARGEM if main is not None else 0.0
    top = float(main[3]) if main is not None else 0.0
    for name, box in boxes.items():
        if name == "cont":
            offsets[name] = (0.0, 0.0)
            continue
        offsets[name] = (edge - float(box[2]), top - float(box[3]))
        top -= float(box[3] - box[1]) + MARGEM
    return offsets


def _anel(coords: np.ndarray) -> str:
    """Return one ring as the text of an SVG path: a start and whole steps from it."""
    points = [(int(x), int(y)) for x, y in coords]
    steps = [(points[0][0], points[0][1])]
    last = points[0]
    for point in points[1:]:
        if point != last:
            steps.append((point[0] - last[0], point[1] - last[1]))
            last = point
    if len(steps) < 4:  # fewer than three distinct corners: nothing to draw
        return ""
    (x, y), moves = steps[0], steps[1:-1]  # the last step closes the ring: z does it
    return f"M{x},{y}l" + " ".join(f"{dx},{dy}" for dx, dy in moves) + "z"


def caminho(forma: BaseGeometry, dx: float, dy: float) -> tuple[str, list[int]]:
    """Return a shape as SVG path text on the sheet, and its box there.

    The sheet has whole metres, x to the east and y to the south, as SVG does.
    """
    rings: list[str] = []
    # holes wound against their outer ring: a renderer then leaves them empty under any fill rule
    for polygon in shapely.get_parts(shapely.orient_polygons(forma)):
        for ring in (polygon.exterior, *polygon.interiors):
            coords = np.asarray(ring.coords)
            placed = np.column_stack((np.rint(coords[:, 0] + dx), np.rint(-(coords[:, 1] + dy))))
            rings.append(_anel(placed))
    text = "".join(rings)
    if not text:
        raise GeografiaError("a territory has no shape left to draw")
    x0, y0, x1, y1 = shapely.bounds(forma)
    box = [round(x0 + dx), round(-(y1 + dy)), round(x1 + dx), round(-(y0 + dy))]
    return text, box


def _regioes(limites: Sequence[Limite]) -> list[tuple[str, list[Limite]]]:
    """Return the autonomous regions as the islands of their frames."""
    islands: dict[str, list[Limite]] = defaultdict(list)
    for limite in limites:
        regiao = QUADROS[limite.quadro][1]
        if regiao is not None and limite.nivel == "distrito":
            islands[regiao].append(limite)
    return sorted(islands.items())


def documentos(limites: Sequence[Limite], edicao: str) -> dict[str, dict[str, object]]:
    """Return the documents of one edition, by name.

    ``base`` has the districts, the islands and the two regions; ``concelho``
    the municipalities; ``freguesia-<district>`` the parishes of each district
    or island. A territory is [name, box, path]. ``indice`` gives, for every
    territory, [name, level], for whoever checks an act against the edition.
    """
    codes = [limite.codigo for limite in limites]
    if len(set(codes)) != len(codes):
        raise GeografiaError(f"CAOP {edicao}: a code is used by two territories")
    offsets = dispor(limites)
    shapes: dict[str, dict[str, list[object]]] = defaultdict(dict)
    index: dict[str, list[object]] = {}
    paths: dict[str, tuple[str, list[int]]] = {}
    for limite in sorted(limites, key=lambda item: item.codigo):
        text, box = caminho(limite.forma, *offsets[grupo(limite)])
        paths[limite.codigo] = (text, box)
        if limite.nivel == "distrito":
            name = "base"
        elif limite.nivel == "concelho":
            name = "concelho"
        else:
            name = f"freguesia-{limite.codigo[:2]}"
        shapes[name][limite.codigo] = [limite.nome, box, text]
        index[limite.codigo] = [limite.nome, limite.nivel]
    for regiao, islands in _regioes(limites):
        boxes = [paths[island.codigo][1] for island in islands]
        box = [
            min(b[0] for b in boxes),
            min(b[1] for b in boxes),
            max(b[2] for b in boxes),
            max(b[3] for b in boxes),
        ]
        text = "".join(paths[island.codigo][0] for island in islands)
        shapes["base"][regiao] = [None, box, text]
        index[regiao] = [None, "regiao"]
    found: dict[str, dict[str, object]] = {
        name: {"edicao": edicao, "limites": content} for name, content in sorted(shapes.items())
    }
    found[INDICE] = {"edicao": edicao, "territorios": index}
    return found


def construir(ficheiros: Iterable[tuple[str, bytes]], edicao: str) -> dict[str, dict[str, object]]:
    """Build the documents of one edition from its GeoPackage files, given as (name, content).

    The files are taken one at a time, so that whoever gives them can let go
    of each before reading the next.
    """
    limites: list[Limite] = []
    seen: set[str] = set()
    names: set[str] = set()
    for nome, conteudo in ficheiros:
        if edicao_do_membro(nome, nome) != edicao:
            raise ParseError(f"{curto(nome)}: not the {edicao} edition")
        if nome in names:
            raise GeografiaError(f"CAOP {edicao}: the file {curto(nome)} comes twice")
        names.add(nome)
        found = ler(conteudo, nome)
        quadro = found[0].quadro
        if quadro in seen:
            raise GeografiaError(f"CAOP {edicao}: two files for the same part of the country")
        seen.add(quadro)
        limites.extend(found)
    if not limites:
        raise GeografiaError(f"CAOP {edicao}: no file")
    return documentos(simplificar(limites), edicao)


def escrever(documents: Mapping[str, Mapping[str, object]], out: Path) -> None:
    """Write the documents of one edition into its folder, replacing what it had."""
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("*.json"):
        old.unlink()
    for name, document in documents.items():
        text = json.dumps(document, ensure_ascii=False, separators=(",", ":"))
        (out / f"{name}.json").write_text(text + "\n", encoding="utf-8")


def edicoes() -> dict[str, list[catalogue.SourceFile]]:
    """Return the catalogued archives of each edition, by edition."""
    found: dict[str, list[catalogue.SourceFile]] = defaultdict(list)
    for item in catalogue.files_for(catalogue.GEOGRAFIA):
        found[item.role.removeprefix("caop-")].append(item)
    return dict(found)


def _ficheiros(data: Path, items: Sequence[catalogue.SourceFile]) -> Iterable[tuple[str, bytes]]:
    """Give the GeoPackage files of the archives of one edition, one archive in memory at a time."""
    for item in items:
        archive = (data / "raw" / item.path).read_bytes()
        members = membros(
            archive, item.path, max_membros=4, max_bytes=MAX_FICHEIRO, max_total=MAX_FICHEIRO
        )
        del archive
        for nome in sorted(members):
            yield nome, members.pop(nome)


def construir_tudo(data: Path) -> dict[str, int]:
    """Build the boundaries of every edition whose archives were fetched.

    Returns how many territories each edition has. An edition with only some
    of its archives on disk is an error: a map would miss a part of the country.
    """
    entries = manifest.load(data / "manifest.yaml")
    counts: dict[str, int] = {}
    for edicao, items in sorted(edicoes().items()):
        present = [item for item in items if (data / "raw" / item.path).is_file()]
        if not present:
            continue
        if len(present) != len(items):
            raise GeografiaError(f"CAOP {edicao}: {len(present)} of {len(items)} archives fetched")
        for item in items:
            entry = entries.get(item.path)
            if entry is None:
                raise GeografiaError(f"{item.path}: not in the manifest")
            manifest.verify(entry, data / "raw")
        documents = construir(_ficheiros(data, items), edicao)
        escrever(documents, data / "processed" / PASTA / edicao)
        index = documents[INDICE]["territorios"]
        counts[edicao] = len(index) if isinstance(index, dict) else 0
    if not counts:
        raise GeografiaError(
            "no archive of the CAOP was fetched; run `eleicoes-pt fetch geografia`"
        )
    return counts


# --- Which edition draws an act ---------------------------------------------------


def normalizar(nome: str) -> str:
    """Return a name without accents, case or punctuation, for comparing two sources."""
    plain = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", " ", plain.casefold()).strip()


@dataclass(frozen=True, slots=True)
class Limites:
    """The editions built, and the names accepted as the same in both sources."""

    indices: Mapping[str, Indice]
    equivalencias: frozenset[tuple[str, str, str]]  # code, name in the act, name in the CAOP

    def mesmo_nome(self, codigo: str, no_ato: str, na_caop: str | None) -> bool:
        """Say whether an act and an edition give a code the same name."""
        if na_caop is None:
            return False
        ours, theirs = normalizar(no_ato), normalizar(na_caop)
        return ours == theirs or (codigo, ours, theirs) in self.equivalencias


def ler_indices(data: Path) -> dict[str, Indice]:
    """Return the territories of each edition built under ``data``, by edition."""
    found: dict[str, Indice] = {}
    folder = data / "processed" / PASTA
    known = edicoes()
    for path in sorted(folder.glob(f"*/{INDICE}.json")):
        if path.parent.name not in known:
            # a folder left by an edition the catalogue no longer has: its sources could not be named
            raise GeografiaError(
                f"{PASTA}/{curto(path.parent.name)}: not an edition of the catalogue"
            )
        loaded = json.loads(path.read_text(encoding="utf-8"))
        territories = loaded.get("territorios") if isinstance(loaded, dict) else None
        if not isinstance(territories, dict) or loaded.get("edicao") != path.parent.name:
            raise GeografiaError(f"{PASTA}/{path.parent.name}: not an index of boundaries")
        found[path.parent.name] = {
            str(code): (None if entry[0] is None else str(entry[0]), str(entry[1]))
            for code, entry in territories.items()
        }
    return found


def ler_equivalencias(path: Path, indices: Mapping[str, Indice]) -> frozenset[tuple[str, str, str]]:
    """Read the names accepted as the same territory (``data/overrides/limites.yaml``).

    An entry for a code that no edition has under the name it gives is an
    error: the correction is no longer needed, or was never right.
    """
    if not path.is_file():
        return frozenset()
    loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
    entries = loaded.get("nomes_equivalentes") if isinstance(loaded, dict) else None
    if not isinstance(entries, list) or set(loaded) != {"nomes_equivalentes"}:
        raise GeografiaError(f"{path.name}: expected the list nomes_equivalentes and nothing else")
    found: set[tuple[str, str, str]] = set()
    for position, entry in enumerate(entries, start=1):
        where = f"{path.name}: entry {position}"
        if not isinstance(entry, dict) or set(entry) != set(_EQUIVALENCIA):
            raise GeografiaError(f"{where}: expected the fields {', '.join(_EQUIVALENCIA)}")
        if not all(isinstance(entry[name], str) and entry[name].strip() for name in _EQUIVALENCIA):
            raise GeografiaError(f"{where}: every field is a text that is not empty")
        code, ours, theirs = (str(entry[name]).strip() for name in _EQUIVALENCIA[:3])
        if not any(
            code in index and index[code][0] is not None and index[code][0] == theirs
            for index in indices.values()
        ):
            raise GeografiaError(f"{where}: no edition gives {curto(code)} that name")
        key = (code, normalizar(ours), normalizar(theirs))
        if key[1] == key[2] or key in found:
            raise GeografiaError(f"{where}: not needed, or given twice")
        found.add(key)
    return frozenset(found)


def ler_limites(data: Path) -> Limites | None:
    """Return what is needed to draw the acts under ``data``; None when nothing was built."""
    indices = ler_indices(data)
    if not indices:
        return None
    return Limites(indices, ler_equivalencias(data / "overrides" / "limites.yaml", indices))


def _preferencia(edicoes: Iterable[str], ano: int) -> list[str]:
    """Order editions for an act: the first one not older than it, then the nearest older."""
    later = sorted(edicao for edicao in edicoes if int(edicao) >= ano)
    earlier = sorted((edicao for edicao in edicoes if int(edicao) < ano), reverse=True)
    return [*later, *earlier]


def _grupos(pares: Iterable[tuple[str, str | None, str]]) -> dict[tuple[str, str], dict[str, str]]:
    """Group (code, name, level) by level and district or island."""
    groups: dict[tuple[str, str], dict[str, str]] = defaultdict(dict)
    for code, name, nivel in pares:
        groups[nivel, code[:2]][code] = name or ""
    return groups


def casar(
    territorios: Iterable[tuple[str, str, str]], ano: int, limites: Limites
) -> dict[str, dict[str, str]]:
    """Return, for an act, the edition that draws each group of its territories.

    ``territorios`` are (code, name, level) as the act has them and ``ano`` the
    year of the act. The answer is document of shapes -> group -> edition,
    where a group is the first two characters of the codes (a district or an
    island), or the identifier of an autonomous region. A group is there only
    when the act and the edition have the same codes in it, at that level, with
    the same names; a region, which is put together here, when the edition has it.
    """
    rows = list(territorios)
    order = _preferencia(limites.indices, ano)
    theirs = {
        edicao: _grupos((code, name, nivel) for code, (name, nivel) in index.items())
        for edicao, index in limites.indices.items()
    }
    ours = _grupos(
        (code, name, NIVEL_DA_CAOP[nivel]) for code, name, nivel in rows if nivel in NIVEL_DA_CAOP
    )
    found: dict[str, dict[str, str]] = defaultdict(dict)
    for (nivel, group), mine in sorted(ours.items()):
        for edicao in order:
            other = theirs[edicao].get((nivel, group))
            if other is None or set(other) != set(mine):
                continue
            if all(limites.mesmo_nome(code, mine[code], other[code]) for code in mine):
                found[CAMADA_DO_NIVEL[nivel]][group] = edicao
                break
    for code, _, nivel in rows:
        if nivel != REGIAO:
            continue
        for edicao in order:
            if limites.indices[edicao].get(code, (None, ""))[1] == REGIAO:
                found[BASE][code] = edicao
                break
    return {camada: dict(sorted(groups.items())) for camada, groups in sorted(found.items())}


def grupos_do_ato(territorios: Iterable[tuple[str, str, str]]) -> dict[str, set[str]]:
    """Return the groups an act has at each document of shapes, drawn or not."""
    found: dict[str, set[str]] = defaultdict(set)
    for code, _, nivel in territorios:
        if nivel == REGIAO:
            found[BASE].add(code)
        elif nivel in NIVEL_DA_CAOP:
            found[CAMADA_DO_NIVEL[NIVEL_DA_CAOP[nivel]]].add(code[:2])
    return found


def cobertura(data: Path, limites: Limites) -> list[tuple[str, str, int, dict[str, int]]]:
    """Return, per built act and document of shapes, the groups it has and those each edition draws."""
    found: list[tuple[str, str, int, dict[str, int]]] = []
    for path in sorted((data / "processed").glob("*/territorio.parquet")):
        ato_id = path.parent.name
        if ato_id.startswith("_"):
            continue
        table = pq.read_table(path, columns=["territorio_id", "nome", "nivel"]).to_pylist()
        rows = [(str(r["territorio_id"]), str(r["nome"] or ""), str(r["nivel"])) for r in table]
        drawn = casar(rows, int(ato_id[-10:-6]), limites)
        for camada, groups in sorted(grupos_do_ato(rows).items()):
            by_edition: dict[str, int] = defaultdict(int)
            for edicao in drawn.get(camada, {}).values():
                by_edition[edicao] += 1
            found.append((ato_id, camada, len(groups), dict(sorted(by_edition.items()))))
    return found


def equivalencias_sem_uso(data: Path, limites: Limites) -> list[str]:
    """Return the codes of the accepted names that the built acts no longer need.

    An entry is needed while some built act gives its code the name it says.
    One whose code the acts have, but never under that name, is out of date;
    one whose code no built act has cannot be judged and is left alone.
    """
    seen: dict[str, set[str]] = defaultdict(set)
    codes = {code for code, _, _ in limites.equivalencias}
    for path in sorted((data / "processed").glob("*/territorio.parquet")):
        if path.parent.name.startswith("_"):
            continue
        for row in pq.read_table(path, columns=["territorio_id", "nome"]).to_pylist():
            if str(row["territorio_id"]) in codes:
                seen[str(row["territorio_id"])].add(normalizar(str(row["nome"] or "")))
    return sorted(
        code for code, ours, _ in limites.equivalencias if code in seen and ours not in seen[code]
    )


_CAMADAS_PT = {
    BASE: "distritos, ilhas e regiões",
    "concelho": "concelhos",
    "freguesia": "freguesias",
}


def relatorio(data: Path, limites: Limites) -> str:
    """Return the report of which acts the maps can draw, as Markdown in pt-PT."""
    editions = sorted(limites.indices)
    lines = [
        "# Mapas: atos e níveis com limites",
        "",
        "Gerado por `eleicoes-pt geo --report`; não editar à mão.",
        "",
        "Um grupo é um distrito, uma ilha ou uma região autónoma. Um grupo de um ato é desenhado",
        "com uma edição da CAOP quando, nesse nível, o ato e a edição têm os mesmos códigos com os",
        "mesmos nomes (ADR 0017). Os grupos em falta não têm mapa: ficam na tabela de territórios.",
        "",
        "| Edição | Territórios |",
        "|---|---:|",
        *(f"| CAOP {edicao} | {len(limites.indices[edicao])} |" for edicao in editions),
        "",
        "| Ato | Nível | Grupos do ato | "
        + " | ".join(f"CAOP {e}" for e in editions)
        + " | Sem mapa |",
        "|---|---|---:|" + "---:|" * (len(editions) + 1),
    ]
    for ato_id, camada, total, by_edition in cobertura(data, limites):
        cells = [str(by_edition.get(edicao, 0)) for edicao in editions]
        missing = total - sum(by_edition.values())
        lines.append(
            f"| {ato_id} | {_CAMADAS_PT[camada]} | {total} | "
            + " | ".join(cells)
            + f" | {missing} |"
        )
    return "\n".join(lines) + "\n"
