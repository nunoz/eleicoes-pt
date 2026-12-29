"""The name of a person as the project shows it (ADR 0034).

Some sources print names in capitals, some in mixed case and some with the
surname alone in capitals. The published name stays in ``nome``; the form
derived here differs from it in case only. No letter, accent, space or mark is
changed, so a misprint in the source is still there.
"""

from __future__ import annotations

import re

PARTICULAS = frozenset({"de", "da", "do", "das", "dos", "e"})
MAX_PALAVRAS = 11  # a longer text is a remark the source left in the column of names
_APOSTROFOS = "'’´`"
_NOTA = re.compile(r"[()/]")
_LETRAS = re.compile(r"[^\W\d_]+")
_D = re.compile(rf"D(?=[{_APOSTROFOS}])", re.IGNORECASE)


def _iniciais(word: str) -> str:
    """Return a word in lower case but for the first letter of each of its parts."""

    def parte(match: re.Match[str]) -> str:
        text = match[0].lower()
        inner = (
            word[match.start() - 1 : match.start()] == "-"
            and word[match.end() : match.end() + 1] == "-"
        )
        first = text[0].upper()
        if (inner and text in PARTICULAS) or len(first) != 1:  # a ligature has no single capital
            return text
        return first + text[1:]

    return _LETRAS.sub(parte, word)


def _palavra(word: str, *, primeira: bool, ultima: bool) -> str:
    if word.lower() in PARTICULAS and not primeira and not ultima:
        return word.lower()
    if word in (word.upper(), word.lower()):
        word = _iniciais(word)
    # "Da" and "D'Almeida" are particles too, in a source that writes the rest in mixed case.
    return word if primeira else _D.sub("d", word, count=1) if _D.match(word) else word


def nome_apresentado(nome: str) -> str:
    """Return a published name with capitals on its words and none on its particles.

    A word that already mixes capitals and small letters is left alone, and so
    is a text with brackets or a slash, or too long to be only a name.
    """
    words = [match for match in re.finditer(r"\S+", nome) if _LETRAS.search(match[0])]
    if not words or len(words) > MAX_PALAVRAS or _NOTA.search(nome):
        return nome
    found = nome
    for place in reversed(range(len(words))):  # from the end, so that the positions hold
        match = words[place]
        shown = _palavra(match[0], primeira=place == 0, ultima=place == len(words) - 1)
        found = found[: match.start()] + shown + found[match.end() :]
    return found
