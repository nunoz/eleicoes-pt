"""A small Markdown to HTML converter for the project's own documents.

It covers what `docs/` uses and nothing else: headings, paragraphs, lists,
tables, block quotes, links, emphasis and inline code. Every piece of text is
escaped; a link is kept only if it is relative or uses http or https, and raw
HTML in the source comes out as text.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from html import escape, unescape

Ligacao = Callable[[str], str]
Titulo = tuple[int, str, str]  # level, anchor, text

_INLINE = re.compile(
    r"`(?P<code>[^`]+)`"
    r"|\[(?P<text>[^\]]+)\]\((?P<url>[^)\s]+)\)"
    r"|<(?P<auto>https?://[^>\s]+)>"
    r"|\*\*(?P<bold>[^*]+)\*\*"
    r"|(?<![\w*])\*(?P<em>[^*\s][^*]*)\*(?![\w*])"
)
_HEADING = re.compile(r"(#{1,6})\s+(.*)")
_ITEM = re.compile(r"(\s*)([-*]|\d+\.)\s+(.*)")
_RULE = re.compile(r"\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?")
# A table with more rows than this is folded: its heading says what it is, and it opens on a click.
TABELA_LONGA = 20
_SAFE = re.compile(r"(https?://|[^:/?#]*([/?#]|$))", re.IGNORECASE)


def _url(url: str, ligar: Ligacao) -> str | None:
    target = ligar(url)
    return target if _SAFE.match(target) else None


def _ancora(url: str, inner: str) -> str:
    outside = ' rel="noopener noreferrer"' if url.lower().startswith("http") else ""
    return f'<a href="{escape(url)}"{outside}>{inner}</a>'


def em_linha(text: str, ligar: Ligacao) -> str:
    """Convert the inline marks of one run of text."""
    out: list[str] = []
    position = 0
    for match in _INLINE.finditer(text):
        out.append(escape(text[position : match.start()]))
        position = match.end()
        if match.group("code") is not None:
            out.append(f"<code>{escape(match.group('code'))}</code>")
        elif match.group("bold") is not None:
            out.append(f"<strong>{em_linha(match.group('bold'), ligar)}</strong>")
        elif match.group("em") is not None:
            out.append(f"<em>{em_linha(match.group('em'), ligar)}</em>")
        else:
            label = match.group("text") or match.group("auto")
            url = _url(match.group("url") or match.group("auto"), ligar)
            inner = em_linha(label, ligar) if match.group("text") else escape(label)
            out.append(_ancora(url, inner) if url is not None else inner)
    out.append(escape(text[position:]))
    return "".join(out)


def _celulas(line: str) -> list[str]:
    inner = line.strip().removeprefix("|").removesuffix("|")
    cells, current, escaped, code = [], [], False, False
    for char in inner:
        if escaped:
            current.append(char)
            escaped = False
        elif char == "\\":
            escaped = True
        elif char == "`":
            code = not code
            current.append(char)
        elif char == "|" and not code:
            cells.append("".join(current).strip())
            current = []
        else:
            current.append(char)
    cells.append("".join(current).strip())
    return cells


def rolar(rotulo: str) -> str:
    """Open the box a wide table scrolls in.

    It takes the keyboard focus, so that the table can be scrolled without a
    pointer, and has a name for whoever hears the page instead of seeing it.
    """
    return f'<div class="rolar" tabindex="0" role="group" aria-label="{escape(rotulo)}">'


def _celula(text: str, ligar: Ligacao) -> str:
    """Return a cell; a link that is one short code is not broken at its hyphens."""
    whole = ' class="inteiro"' if re.fullmatch(r"\[[^\]\s]{1,20}\]\([^)\s]+\)", text) else ""
    return f"<td{whole}>{em_linha(text, ligar)}</td>"


def _tabela(lines: list[str], ligar: Ligacao) -> str:
    head = "".join(f'<th scope="col">{em_linha(c, ligar)}</th>' for c in _celulas(lines[0]))
    rows = [
        "<tr>" + "".join(_celula(c, ligar) for c in _celulas(line)) + "</tr>" for line in lines[2:]
    ]
    table = (
        rolar("Tabela")
        + "<table><thead><tr>"
        + head
        + "</tr></thead><tbody>"
        + "".join(rows)
        + "</tbody></table></div>"
    )
    if len(rows) <= TABELA_LONGA:
        return table
    return f'<details class="mais"><summary>Ver a tabela ({len(rows)} linhas)</summary>{table}</details>'


def _lista(lines: list[str], ligar: Ligacao) -> str:
    """Convert a list; an item indented under another opens a list inside it."""
    first = _ITEM.match(lines[0])
    base = len(first.group(1)) if first else 0
    tag = "ol" if first and first.group(2)[0].isdigit() else "ul"
    items: list[list[str]] = []
    for line in lines:
        match = _ITEM.match(line)
        if match is not None and len(match.group(1)) <= base:
            items.append([match.group(3)])
        else:
            items[-1].append(line)
    out = [f"<{tag}>"]
    for item in items:
        text, inner = [item[0]], []
        for line in item[1:]:
            (inner if inner or _ITEM.match(line) else text).append(line)
        body = em_linha(" ".join(part.strip() for part in text), ligar)
        out.append(f"<li>{body}{_lista(inner, ligar) if inner else ''}</li>")
    out.append(f"</{tag}>")
    return "".join(out)


def _ate(lines: list[str], start: int, dentro: Callable[[str], bool]) -> int:
    end = start
    while end < len(lines) and dentro(lines[end]):
        end += 1
    return end


def _identificador(text: str, usados: list[Titulo]) -> str:
    """Return the anchor GitHub gives a heading, numbered where the document repeats it."""
    base = re.sub(r"[^\w\- ]", "", text.lower()).replace(" ", "-") or "seccao"
    taken = {anchor for _, anchor, _ in usados}
    anchor, number = base, 0
    while anchor in taken:
        number += 1
        anchor = f"{base}-{number}"
    return anchor


def _um_bloco(
    lines: list[str], index: int, ligar: Ligacao, nivel: int, titulos: list[Titulo] | None
) -> tuple[str, int]:
    """Convert the block that starts at a line; return it and the line after it."""
    line, after = lines[index], index + 1
    heading = _HEADING.fullmatch(line.strip())
    if heading is not None:
        level = min(6, len(heading.group(1)) + nivel)
        inner = em_linha(heading.group(2), ligar)
        if titulos is None:
            return f"<h{level}>{inner}</h{level}>", after
        text = unescape(re.sub(r"<[^>]*>", "", inner)).strip()
        anchor = _identificador(text, titulos)
        titulos.append((level, anchor, text))
        return f'<h{level} id="{escape(anchor)}">{inner}</h{level}>', after
    ruled = after < len(lines) and _RULE.fullmatch(lines[after].strip())
    if line.lstrip().startswith("|") and ruled:
        end = _ate(lines, after, lambda text: text.lstrip().startswith("|"))
        return _tabela(lines[index:end], ligar), end
    if _ITEM.match(line):
        end = _ate(
            lines,
            after,
            lambda text: bool(_ITEM.match(text) or (text.startswith(" ") and text.strip())),
        )
        return _lista(lines[index:end], ligar), end
    if line.startswith(">"):
        end = _ate(lines, after, lambda text: text.startswith(">"))
        quoted = "\n".join(part.removeprefix(">").removeprefix(" ") for part in lines[index:end])
        return f"<blockquote>{para_html(quoted, ligar, nivel=nivel)}</blockquote>", end
    end = _ate(lines, after, lambda text: bool(text.strip()) and not _bloco(text))
    text = " ".join(part.strip() for part in lines[index:end])
    return f"<p>{em_linha(text, ligar)}</p>", end


def para_html(
    source: str,
    ligar: Ligacao = lambda url: url,
    *,
    nivel: int = 0,
    titulos: list[Titulo] | None = None,
) -> str:
    """Convert a document; ``nivel`` is added to the level of every heading.

    With ``titulos`` each heading outside a quote gets an anchor, and the list
    is filled with them in order.
    """
    lines = source.splitlines()
    out: list[str] = []
    index = 0
    while index < len(lines):
        if not lines[index].strip():
            index += 1
            continue
        block, index = _um_bloco(lines, index, ligar, nivel, titulos)
        out.append(block)
    return "\n".join(out)


def _bloco(line: str) -> bool:
    """Say whether a line starts a block that ends the paragraph before it."""
    return bool(
        _HEADING.fullmatch(line.strip())
        or line.lstrip().startswith("|")
        or line.startswith(">")
        or _ITEM.match(line)
    )
