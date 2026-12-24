"""Reading the members of a ZIP archive in memory, within limits.

Archives are untrusted input: nothing is unpacked to disk, the number of
members and the size of each are capped, and an encrypted member, one that is
larger than it says or one whose name repeats is an error.
"""

from __future__ import annotations

import io
import zipfile

from eleicoes_pt.model import ParseError


def membros(conteudo: bytes, origem: str, *, max_membros: int, max_bytes: int) -> dict[str, bytes]:
    """Return the members of an archive by name, with the spaces around names cut."""
    try:
        archive = zipfile.ZipFile(io.BytesIO(conteudo))
    except zipfile.BadZipFile as error:
        raise ParseError(f"{origem}: not a ZIP archive") from error
    with archive:
        infos = archive.infolist()
        if not 0 < len(infos) <= max_membros:
            raise ParseError(f"{origem}: {len(infos)} members in the archive")
        found: dict[str, bytes] = {}
        for info in infos:
            name = info.filename.strip()
            if info.flag_bits & 0x1 or info.file_size > max_bytes or name in found:
                raise ParseError(f"{origem}: unexpected member {name!r}")
            try:
                with archive.open(info) as member:
                    content = member.read(max_bytes + 1)
            except (zipfile.BadZipFile, OSError, RuntimeError, NotImplementedError) as error:
                raise ParseError(f"{origem}: cannot read the member {name!r}") from error
            if len(content) > max_bytes:
                raise ParseError(f"{origem}: the member {name!r} is too large")
            found[name] = content
    return found
