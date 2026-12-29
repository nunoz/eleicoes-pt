"""Release package: the processed tables as the files a version publishes.

    eleicoes-pt export --versao 0.1.0     write the archives to ``dist/dados``

The results go into one archive and the names of candidates into another, so
that a version can be published without personal data (ADR 0006, ADR 0011).
The archive of names is written only on request and only when the suppression
list exists, even if empty.

Each archive keeps the tables as they were built, one folder per act, and adds
the main tables of every act as one compressed CSV each. The same tables give
the same bytes: members are sorted and carry no time of their own.
"""

from __future__ import annotations

import csv
import gzip
import hashlib
import io
import re
import zipfile
from collections import Counter
from pathlib import Path

import pyarrow.parquet as pq

from eleicoes_pt import cargos, correspondencia, siglas
from eleicoes_pt.atos import ATOS
from eleicoes_pt.pessoas import PASTA, PessoasError, carregar_supressao
from eleicoes_pt.pessoas import SCHEMAS as PESSOAS

# Tables without the name of any candidate.
RESULTADOS = (
    "ato",
    "fonte",
    "fonte_ficheiro",
    "fonte_nota",
    "territorio",
    "territorio_alias",
    "resultado",
    "resultado_opcao",
    "resultado_fonte",
    "resultado_opcao_fonte",
)
# Tables also given as one CSV for all acts; the act goes in the first column.
EM_CSV = ("ato", "fonte", "fonte_nota", "territorio", "resultado", "resultado_opcao")
CANDIDATURAS = "candidatura"
_VERSAO = re.compile(r"\d+\.\d+\.\d+([a-z0-9.-]*)")
_EPOCH = (1980, 1, 1, 0, 0, 0)

LEIA_ME = """# eleicoes-pt {versao} — {titulo}

Conjunto de dados aberto dos atos eleitorais em Portugal desde 25 de abril de 1974.
Código, documentação e relatórios de qualidade: <https://github.com/nunoz/eleicoes-pt>.

## Conteúdo

{conteudo}

{ficheiros}
## Fontes

{fontes}

## Licença

Compilação e acrescentos do projeto: CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/deed.pt>),
com atribuição a cada fonte acima. A licença não concede direitos sobre dados pessoais.
{pessoal}"""

FICHEIROS_DOS_RESULTADOS = """- `<ato>/<tabela>.parquet`: as tabelas de cada ato, tal como foram construídas.
- `csv/<tabela>.csv.gz`: as mesmas linhas de todos os atos num só ficheiro, com `ato_id` na primeira
  coluna.
- `_territorio/territorio_correspondencia.parquet`: que território de uma lista do INE é que
  território da lista seguinte (igual, renomeado, recodificado, agregado, desagregado, reposto), tal
  como os documentos do INE o dizem. Um código sozinho não liga dois atos: liga-os esta tabela.
- `_partidos/lista_identidade.parquet`, `partido.parquet` e `coligacao_partido.parquet`: a que
  partido, coligação ou grupo de cidadãos corresponde cada sigla publicada. É derivado pelo projeto:
  procura-se primeiro a linha do ato, da sigla e do concelho e, se não houver, a do ato sem
  concelho. Um grupo de cidadãos só tem identidade dentro de um ato e de um concelho (ADR 0033).
- `manifest.yaml`: de onde veio cada ficheiro de origem (endereço, data de consulta, `sha256`). Os
  ficheiros de origem não são redistribuídos.

Cada linha de resultado traz `fonte_id` e `fonte_local`: a fonte e o sítio exato de onde o valor foi
lido. Nenhum valor é estimado nem recalculado. `resultado` tem um valor por território e órgão (o
definitivo, quando existe); `resultado_fonte` tem todos, lado a lado. O que as fontes não publicam
está descrito em `docs/coverage.md` no repositório.
"""

FICHEIROS_DAS_CANDIDATURAS = """- `<ato>/candidatura.parquet`: as candidaturas de cada ato, uma linha por nome e por fonte. O
  território e a lista de cada uma leem-se nas tabelas do mesmo ato, no arquivo de resultados da
  mesma versão.
- `<ato>/cargo_derivado.parquet`: os cargos que o projeto deriva (presidente da câmara e
  presidente da junta): a candidatura do primeiro eleito da lista mais votada, com a regra usada.
  Não é dado de nenhuma fonte e não diz quem tomou posse (ADR 0021).
- `<ato>/cargo_publicado.parquet`: os presidentes de câmara eleitos de 1976 a 2005 e o candidato
  eleito Presidente da República de 1976 a 2026, com o nome que a CNE imprime (ADR 0027,
  ADR 0029 e ADR 0031). Não estão ligados a nenhuma candidatura nem a
  nenhuma pessoa de `_pessoas`.
- `_pessoas/pessoa_ligacao.parquet` e `_pessoas/pessoa.parquet`: que candidaturas o projeto atribui
  à mesma pessoa, com o método e a confiança de cada ligação.

Cada candidatura traz `fonte_id` e `fonte_local`: a fonte e o sítio exato de onde foi lida. `nome` é o
que a fonte escreve, e nenhum é corrigido nem completado. `nome_apresentado` é derivado pelo projeto:
o mesmo nome com maiúsculas só na inicial de cada palavra e as partículas em minúsculas (ADR 0034). O que as fontes não publicam está descrito em `docs/coverage.md`
no repositório.
"""

SEM_NOMES = """
Este arquivo não tem a tabela de candidaturas: os nomes de candidatos e de eleitos ficam num arquivo
próprio da mesma versão, publicado por decisão registada em `docs/privacy.md`. Os nomes dos candidatos à Presidência da República fazem parte dos resultados oficiais e
constam das opções de voto.
"""

COM_NOMES = """
## Dados pessoais

Este arquivo tem nomes de candidatos e de eleitos, tal como as fontes oficiais os publicam: nome, ato,
órgão, território, lista, posição, efetivo ou suplente, eleito. A ligação entre atos (`_pessoas`) é
uma inferência do projeto, com o método indicado, e `pessoa_id` muda entre versões. Quem reutiliza os
nomes é responsável autónomo pelo tratamento. Retificação e oposição: `docs/privacy.md` no repositório.
"""


class ExportError(RuntimeError):
    """The release package cannot be written from the data at hand."""


def _atos(data: Path, completo: bool) -> list[str]:
    built = [ato_id for ato_id in ATOS if (data / "processed" / ato_id / "ato.parquet").is_file()]
    missing = sorted(set(ATOS) - set(built))
    if not built:
        raise ExportError("no act is built")
    if completo and missing:
        raise ExportError(f"{len(missing)} acts are not built, the first is {missing[0]}")
    return sorted(built, key=lambda ato_id: (ATOS[ato_id].data, ato_id))


def _csv(data: Path, atos: list[str], table: str) -> bytes:
    """Return the rows of a table in every act as a compressed CSV with the same bytes each time."""
    text = io.StringIO(newline="")
    writer = csv.writer(text, lineterminator="\n")
    header: list[str] | None = None
    for ato_id in atos:
        read = pq.read_table(data / "processed" / ato_id / f"{table}.parquet")
        names = [name for name in read.column_names if name != "ato_id"]
        if header is None:
            header = names
            writer.writerow(["ato_id", *names])
        elif names != header:
            raise ExportError(f"{ato_id}: unexpected columns in {table}")
        columns = [read.column(name).to_pylist() for name in names]
        for row in zip(*columns, strict=True):
            writer.writerow([ato_id, *("" if cell is None else cell for cell in row)])
    packed = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", fileobj=packed, mtime=0) as stream:
        stream.write(text.getvalue().encode("utf-8"))
    return packed.getvalue()


def _fontes(data: Path, atos: list[str]) -> str:
    """Return the list of the entities behind the sources, with how many sources each has."""
    found: Counter[tuple[str, str]] = Counter()
    for ato_id in atos:
        for row in pq.read_table(data / "processed" / ato_id / "fonte.parquet").to_pylist():
            kind = "oficial" if row["tipo"] == "oficial" else "não oficial"
            found[str(row["entidade"]), kind] += 1
    return "\n".join(
        f"- {entidade} ({kind}): {count} fontes de atos"
        for (entidade, kind), count in sorted(found.items())
    )


def _arquivo(path: Path, members: dict[str, bytes]) -> None:
    """Write a ZIP archive whose bytes depend only on its members."""
    with zipfile.ZipFile(path, "w") as archive:
        for name in sorted(members):
            info = zipfile.ZipInfo(name, date_time=_EPOCH)
            # Parquet and gzip are compressed already.
            stored = name.endswith((".parquet", ".gz"))
            info.compress_type = zipfile.ZIP_STORED if stored else zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, members[name])


def _tabelas(data: Path, atos: list[str], tables: tuple[str, ...]) -> dict[str, bytes]:
    members: dict[str, bytes] = {}
    for ato_id in atos:
        for table in tables:
            path = data / "processed" / ato_id / f"{table}.parquet"
            if not path.is_file():
                raise ExportError(f"{ato_id}: table {table} is missing; build the act again")
            members[f"{ato_id}/{table}.parquet"] = path.read_bytes()
    return members


def _resultados(data: Path, atos: list[str], versao: str, completo: bool) -> dict[str, bytes]:
    members = _tabelas(data, atos, RESULTADOS)
    ties = data / "processed" / correspondencia.PASTA / f"{correspondencia.TABELA}.parquet"
    if ties.is_file():
        members[f"{correspondencia.PASTA}/{ties.name}"] = ties.read_bytes()
    elif completo:
        raise ExportError(
            "the table of the territories across lists is missing; run `eleicoes-pt territorios`"
        )
    for name in siglas.SCHEMAS:
        path = data / "processed" / siglas.PASTA / f"{name}.parquet"
        if path.is_file():
            members[f"{siglas.PASTA}/{name}.parquet"] = path.read_bytes()
        elif completo:
            raise ExportError("the tables of the siglas are missing; run `eleicoes-pt siglas`")
    rows = sum(
        pq.read_metadata(data / "processed" / ato_id / "resultado.parquet").num_rows
        for ato_id in atos
    )
    for table in EM_CSV:
        members[f"csv/{table}.csv.gz"] = _csv(data, atos, table)
    manifest = data / "manifest.yaml"
    if not manifest.is_file():
        raise ExportError("data/manifest.yaml is missing")
    members["manifest.yaml"] = manifest.read_bytes()
    members["LEIA-ME.md"] = LEIA_ME.format(
        versao=versao,
        titulo="resultados",
        conteudo=f"{len(atos)} atos eleitorais e {rows} resultados por território e órgão.",
        ficheiros=FICHEIROS_DOS_RESULTADOS,
        fontes=_fontes(data, atos),
        pessoal=SEM_NOMES,
    ).encode("utf-8")
    return members


def _sem_suprimidos(data: Path, atos: list[str]) -> None:
    """Fail if a table still has a name on the suppression list: its act was not rebuilt."""
    try:
        supressao = carregar_supressao(data / "overrides" / "supressao.yaml")
    except PessoasError as error:
        raise ExportError(str(error)) from error
    if not supressao.nomes:
        return
    stale: set[str] = set()
    for ato_id in atos:
        for table in (CANDIDATURAS, cargos.PUBLICADO):
            path = data / "processed" / ato_id / f"{table}.parquet"
            names = pq.read_table(path, columns=["nome"]).column("nome").to_pylist()
            if any(supressao.abrange(ato_id, str(name)) for name in names):
                stale.add(ato_id)
    if stale:
        raise ExportError(
            f"names on the suppression list are still in {len(stale)} acts; "
            f"build them again: {', '.join(sorted(stale))}"
        )


def _candidaturas(data: Path, atos: list[str], versao: str) -> dict[str, bytes]:
    if not (data / "overrides" / "supressao.yaml").is_file():
        raise ExportError(
            "the suppression list (data/overrides/supressao.yaml) is missing; a version with names "
            "needs it, even if empty"
        )

    def linhas(ato_id: str, table: str) -> int:
        return pq.read_metadata(data / "processed" / ato_id / f"{table}.parquet").num_rows

    com = [a for a in atos if linhas(a, CANDIDATURAS) or linhas(a, cargos.PUBLICADO)]
    _sem_suprimidos(data, com)
    old = [
        ato_id
        for ato_id in com
        for table in (CANDIDATURAS, cargos.PUBLICADO)
        if "nome_apresentado"
        not in pq.read_schema(data / "processed" / ato_id / f"{table}.parquet").names
    ]
    if old:
        raise ExportError(f"acts built before the names shown; rebuild {sorted(set(old))}")
    members = _tabelas(data, com, (CANDIDATURAS, cargos.TABELA, cargos.PUBLICADO))
    rows = sum(linhas(ato_id, CANDIDATURAS) for ato_id in com)
    offices = sum(linhas(ato_id, cargos.PUBLICADO) for ato_id in com)
    for name in PESSOAS:
        path = data / "processed" / PASTA / f"{name}.parquet"
        if not path.is_file():
            raise ExportError("the tables of people are missing; run `eleicoes-pt link`")
        members[f"{PASTA}/{name}.parquet"] = path.read_bytes()
    members["LEIA-ME.md"] = LEIA_ME.format(
        versao=versao,
        titulo="candidaturas",
        conteudo=(
            f"{rows} candidaturas com nome e {offices} cargos publicados pela CNE, "
            f"de {len(com)} atos, e a ligação das candidaturas entre atos."
        ),
        ficheiros=FICHEIROS_DAS_CANDIDATURAS,
        fontes=_fontes(data, com),
        pessoal=COM_NOMES,
    ).encode("utf-8")
    return members


def exportar(
    data: Path, out: Path, versao: str, *, com_pessoas: bool = False, completo: bool = True
) -> dict[str, int]:
    """Write the archives of a version and their checksums; return the size of each file.

    Without ``com_pessoas`` nothing with the name of a candidate is written.
    ``completo`` demands every act the pipeline knows.
    """
    if not _VERSAO.fullmatch(versao):
        raise ExportError(f"{versao!r} is not a version such as 0.1.0")
    atos = _atos(data, completo)
    packages = {f"eleicoes-pt-{versao}-resultados.zip": _resultados(data, atos, versao, completo)}
    if com_pessoas:
        packages[f"eleicoes-pt-{versao}-candidaturas.zip"] = _candidaturas(data, atos, versao)
    out.mkdir(parents=True, exist_ok=True)
    sizes: dict[str, int] = {}
    sums: list[str] = []
    for name, members in packages.items():
        _arquivo(out / name, members)
        content = (out / name).read_bytes()
        sizes[name] = len(content)
        sums.append(f"{hashlib.sha256(content).hexdigest()}  {name}\n")
    (out / "SHA256SUMS").write_text("".join(sums), encoding="utf-8")
    sizes["SHA256SUMS"] = len("".join(sums))
    return sizes
