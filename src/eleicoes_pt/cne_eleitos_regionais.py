"""Those elected in the regional elections, from the CNE's official maps and from its book.

Both sources print, besides the results, the names of the deputies elected.

The **maps** of 1996 to 2020 have a list under a title of their own ("Relação
dos deputados eleitos"): each constituency, then each list with the number of
those it elected, then their names, each closed by a full stop. The number is
what the reading is checked against: a list with more names, or fewer, fails.

The **book** has one page for each act and region, with the names under the
sigla of each list and the number of them in brackets. It never says in which
constituency a deputy was elected, so its names belong to the region.

The place of a name among those of its list is the one in which it is printed.
No message quotes a name: a line that is not understood is described by its
page and its shape.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from datetime import date

from eleicoes_pt.model import ParseError, forma
from eleicoes_pt.sgmai_al import MESES

MAX_ELEITOS = 150  # in one region; the fullest act has 68
MAX_LINHAS_DE_UMA_PECA = 3  # a name, or the heading of a list, over several lines
MAX_LINHAS_DO_TITULO = 40
MAX_LINHA = 1000  # characters: a line of the journal has a tenth of that
MAX_LISTAS = 150  # with someone elected, in one region
MAX_CIRCULOS = 20
MAX_CELULAS = 200  # in one line of the book
NOTA_ORDEM = (
    "A ordem de cada eleito é a que tem entre os da sua lista, tal como a fonte os imprime. "
    "A fonte não diz que lugar ocupava na lista de candidatos."
)
NOTA_COLADAS = (
    "Nomes com palavras coladas no texto extraído do ficheiro: {n}. Ficam como foram lidos."
)
NOTA_REGIAO = (
    "O livro dá os eleitos por lista e para toda a região, sem dizer em que círculo foi eleito "
    "cada um; ficam ligados à região."
)

_REGIAO = re.compile(r"AssembleiaLegislativa(?:Regional|daRegiãoAutónoma)d(?:os|a)(Açores|Madeira)")
_COLADAS = re.compile(r"[a-zß-öø-ÿ][A-ZÀ-ÖØ-Þ]")
_JORNAL = re.compile(r"di[aá]rio\s*da\s*rep[uú]blica|^N\.\s?[oº].*\bPág\.", re.IGNORECASE)
_FIM = re.compile(
    r"^(?:Comissão\s*Nacional\s*de\s*Eleições|Mapa\s*oficial|Eleição\s+da|C[ií]rculos\b)",
    re.IGNORECASE,
)
_CIRCULO = re.compile(
    r"^(?:\d{1,2}\s*[—–-]\s*)?C[ií]rculo\s+(?:eleitoral\s+)?"
    r"(?:(?P<compensacao>regional\s+de\s+compensação)|(?:do|da|dos|das|de)\s+(?P<nome>\D+?))"
    r"\s*(?:\((?P<n>\d{1,2})\))?$",
    re.IGNORECASE,
)
# A list: its sigla, a dash (the map of 1996 lacks one) and its name, with the number of elected;
# one list of 2019 has its sigla and its number alone.
_INICIO_DE_LISTA = re.compile(
    r"^(?P<sigla>[A-Z](?:[A-Z./ -]*[A-Z.])?)"
    r"(?:\s*[—–]|(?=\s[A-ZÀ-Ý][a-zà-ÿ]+\s.*\(\d)|(?=\s\(\d{1,2}\)\s*:$))"
)
_FIM_DE_LISTA = re.compile(r"\((?P<n>\d{1,2})\)\s*:$")
# The text of the journal puts a space before some hyphens ("PPD -PSD").
_HIFEN = re.compile(r"(?<=[A-Za-zÀ-ÿ]) -(?=[A-Za-zÀ-ÿ])")
_NOME = re.compile(r"[A-ZÀ-Ý][A-Za-zÀ-ÿ'’.-]*(?: [A-Za-zÀ-ÿ'’.-]+)+")
_CONTA = re.compile(r"\((\d{1,3})\)")
_SIGLA = re.compile(r"[A-Z][A-Z/.\-]*[A-Z]")
_DIA = re.compile(r"(\d{1,2}) ([A-ZÇ]+) (\d{4})")
_LETRA = re.compile(r"(?:^|\s)[A-ZÀ-Ý]$")
_CABECALHOS = ("RESULTADOSELEITORAIS", "ASSEMBLEIASLEGISLATIVASREGIONAIS", "CANDIDATOSELEITOS")
_REGIOES = {"AÇORES": "Açores", "MADEIRA": "Madeira"}


@dataclass(slots=True)
class ListaDeEleitos:
    """The names one source gives as elected for one list, in the order it prints them."""

    circulo: str | None  # as printed; None for the whole region
    sigla: str
    esperados: int  # how many the source says there are
    where: str
    nomes: list[str] = field(default_factory=list[str])


COMPENSACAO = "Círculo Regional de Compensação"


def validar_nome(text: str, where: str) -> str:
    """Return a name as printed, or fail where the text does not have the form of one."""
    name = " ".join(text.split()).removesuffix(".").rstrip()
    if not _NOME.fullmatch(name):
        raise ParseError(f"{where}: not a name: {forma(text)}")
    return name


def notas_dos_eleitos(listas: Sequence[ListaDeEleitos]) -> dict[str, str]:
    """Return what a reader of the names has to know, without naming anyone."""
    notes = {"nota eleitos": NOTA_ORDEM}
    glued = sum(_COLADAS.search(name) is not None for lista in listas for name in lista.nomes)
    if glued:
        notes["nota nomes"] = NOTA_COLADAS.format(n=glued)
    return notes


def colar(before: str, line: str, where: str) -> str:
    """Join a line to the one before it: a word cut by a hyphen loses it."""
    if not before.endswith("-"):
        return f"{before} {line}".strip()
    if line.startswith("-") and line[1:2].isupper():
        return before + line[1:]  # the hyphen of two joined surnames, printed on both lines
    if not line[:1].islower():
        # The hyphen may be of the word itself: the text does not say.
        raise ParseError(f"{where}: a hyphen at the end of a line: {forma(line)}")
    return before[:-1] + line


@dataclass(slots=True)
class Relacao:
    """The list of those elected of one region while it is read."""

    listas: list[ListaDeEleitos] = field(default_factory=list[ListaDeEleitos])
    circulo: str | None = None
    circulos: dict[str, int | None] = field(default_factory=dict[str, int | None])
    aberta: bool = False
    pendente: str = ""  # a name, or the heading of a list, that goes on
    em_lista: bool = False  # whether what goes on is the heading of a list
    linhas: int = 0  # lines it has so far
    max_eleitos: int = MAX_ELEITOS
    max_circulos: int = MAX_CIRCULOS

    def _completa(self) -> bool:
        return not self.listas or len(self.listas[-1].nomes) == self.listas[-1].esperados

    def circulo_completo(self) -> bool:
        """Say whether the last constituency has everyone it says it elected."""
        if not self.circulo or not self._completa() or self.pendente or self.em_lista:
            return False
        elected = sum(x.esperados for x in self.listas if x.circulo == self.circulo)
        return elected == self.circulos[self.circulo]

    def fechar(self, where: str) -> None:
        """End what is open: the last name of a list may lack its full stop."""
        if self.em_lista:
            raise ParseError(f"{where}: the heading of a list does not end")
        if self.pendente:
            self._juntar_nome(self.pendente, where)
        if not self._completa():
            last = self.listas[-1]
            raise ParseError(
                f"{last.where}: {len(last.nomes)} names for the {last.esperados} the list elected"
            )

    def _continua_inicial(self, line: str) -> bool:
        """Say whether a line is the rest of a name whose own line ended in an initial.

        The full stop of the initial looks like that of the name; a word alone is no name.
        """
        if self.pendente or not self.listas or not self.listas[-1].nomes:
            return False
        return " " not in line and _LETRA.search(self.listas[-1].nomes[-1]) is not None

    def _juntar_nome(self, text: str, where: str) -> None:
        if self._completa():
            raise ParseError(f"{where}: a name more than the list elected: {forma(text)}")
        self.listas[-1].nomes.append(validar_nome(text, where))
        self.pendente, self.linhas = "", 0

    def _abrir_circulo(self, match: re.Match[str], where: str) -> None:
        self.fechar(where)
        name = COMPENSACAO if match["compensacao"] else " ".join(match["nome"].split())
        if name in self.circulos:
            raise ParseError(f"{where}: a constituency for the second time")
        if len(self.circulos) >= self.max_circulos:
            raise ParseError(f"{where}: more constituencies than a region has")
        self.circulos[name] = int(match["n"]) if match["n"] else None
        self.circulo, self.aberta = name, True

    def _lista(self, text: str, where: str) -> None:
        start, end = _INICIO_DE_LISTA.match(text), _FIM_DE_LISTA.search(text)
        if end is None:
            self.pendente, self.em_lista = text, True
            return
        if start is None or self.circulo is None:
            raise ParseError(f"{where}: a list without a sigla: {forma(text)}")
        if len(self.listas) >= MAX_LISTAS:
            raise ParseError(f"{where}: more lists than a region elects from")
        sigla = start["sigla"].strip()
        if any(x.circulo == self.circulo and x.sigla == sigla for x in self.listas):
            raise ParseError(f"{where}: a list for the second time in a constituency")
        self.listas.append(ListaDeEleitos(self.circulo, sigla, int(end["n"]), where))
        self.pendente, self.em_lista, self.linhas = "", False, 0

    def linha(self, line: str, where: str) -> None:
        """Read one line of the list."""
        match = _CIRCULO.match(line)
        if match is not None:
            self._abrir_circulo(match, where)
            return
        if not self.aberta or _JORNAL.search(line):
            return
        if _FIM.match(line):
            self.fechar(where)
            self.aberta = False
            return
        self.linhas += 1
        if self.linhas > MAX_LINHAS_DE_UMA_PECA:
            raise ParseError(f"{where}: too many lines for a name: {forma(line)}")
        if self.em_lista:
            self._lista(colar(self.pendente, line, where), where)
        elif _INICIO_DE_LISTA.match(line):
            self.fechar(where)
            self.linhas = 1
            self._lista(line, where)
        else:
            if self._continua_inicial(line):
                before = self.listas[-1].nomes.pop()
                self.pendente = f"{before}."
            text = colar(self.pendente, line, where)
            if text.endswith("."):
                self._juntar_nome(text, where)
            else:
                self.pendente = text

    def conferir(self, origem: str) -> None:
        """Check the number of elected each constituency says it has."""
        self.fechar(origem)
        for name, stated in self.circulos.items():
            found = sum(x.esperados for x in self.listas if x.circulo == name)
            if not found or (stated is not None and stated != found):
                raise ParseError(f"{origem}: {found} elected, not {stated}, in {forma(name)}")
        if sum(x.esperados for x in self.listas) > self.max_eleitos:
            raise ParseError(f"{origem}: more elected than the organ has")


def linhas_do_texto(textos: Sequence[str], origem: str) -> Iterator[tuple[str, str]]:
    """Yield every line with text of the pages of a map, with the place where it is."""
    for page, text in enumerate(textos, start=1):
        for number, raw in enumerate(text.splitlines(), start=1):
            if len(raw) > MAX_LINHA:
                raise ParseError(f"{origem}#p{page}l{number}: a line of {len(raw)} characters")
            line = _HIFEN.sub("-", " ".join(raw.split()))
            if line:
                yield line, f"{origem}#p{page}l{number}"


def _regiao_do_titulo(above: Sequence[str], where: str) -> str:
    """Return the region named last in the lines that lead to a first constituency."""
    joined = "".join("".join(line.split()).removesuffix("-") for line in above)
    named = _REGIAO.findall(joined)
    if not named:
        raise ParseError(f"{where}: a constituency under no title of a region")
    return named[-1]


def ler_mapa(textos: Sequence[str], regiao: str, origem: str) -> list[ListaDeEleitos]:
    """Read the elected of one region from the running text of the pages of a map.

    A file may have the lists of both regions: a list is of the region its
    title names last before the first constituency.
    """
    relacao = Relacao()
    above: list[str] = []
    outra = False  # inside the list of the other region
    for line, where in linhas_do_texto(textos, origem):
        if not relacao.aberta:
            above = [*above[1 - MAX_LINHAS_DO_TITULO :], line]
            outra = outra and not _FIM.match(line)
            if outra or not _CIRCULO.match(line):
                continue
            outra = _regiao_do_titulo(above, where) != regiao
            if outra:
                continue
            if relacao.listas:
                raise ParseError(f"{where}: the elected of the region are in the file twice")
        relacao.linha(line, where)
    if not relacao.listas:
        raise ParseError(f"{origem}: no elected of {regiao} in the file")
    relacao.conferir(origem)
    return relacao.listas


def _celulas(cells: Sequence[str]) -> str:
    """Join the cells of a line that are one name: the kerning may part its first letter."""
    text = ""
    for cell in cells:
        glued = _LETRA.search(text) is not None and cell[:1].islower()
        text = text + cell if glued or not text else f"{text} {cell}"
    return text


@dataclass(slots=True)
class _PaginaDoLivro:
    where: str
    regioes: list[str] = field(default_factory=list[str])
    datas: list[date] = field(default_factory=list[date])
    totais: list[int] = field(default_factory=list[int])
    listas: list[ListaDeEleitos] = field(default_factory=list[ListaDeEleitos])
    por_contar: bool = False  # the last list has not said how many it elected

    def _titulo(self, cell: str) -> bool:
        """Say whether a cell is of the title, which may share its line with a name."""
        day = _DIA.fullmatch(cell)
        if day is not None:
            month = MESES.get(day[2].lower())
            if month is None:
                raise ParseError(f"{self.where}: unknown month over the elected")
            try:
                self.datas.append(date(int(day[3]), month, int(day[1])))
            except ValueError as error:
                raise ParseError(f"{self.where}: a date that does not exist") from error
        return day is not None or "".join(cell.split()) == _CABECALHOS[2]

    def linha(self, cells: tuple[str, ...]) -> None:
        """Read one line: a heading, a number, or a name with what stands before it."""
        if len(cells) > MAX_CELULAS:
            raise ParseError(f"{self.where}: {len(cells)} cells in a line of the elected")
        rest = [cell for cell in cells if not self._titulo(cell)]
        text = " ".join(rest)
        if not rest or "".join(text.split()) in _CABECALHOS or text.isdigit():
            return
        if text in _REGIOES:
            self.regioes.append(_REGIOES[text])
            return
        if _SIGLA.fullmatch(rest[0]) and len(rest) > 1:
            if self.por_contar:
                raise ParseError(f"{self.where}: a list that does not say how many it elected")
            self.listas.append(ListaDeEleitos(None, rest[0], 0, self.where))
            self.por_contar, rest = True, rest[1:]
        elif (count := _CONTA.fullmatch(rest[0])) is not None:
            if self.por_contar:
                self.listas[-1].esperados, self.por_contar = int(count[1]), False
            else:
                self.totais.append(int(count[1]))
            rest = rest[1:]
        if not rest:
            return
        if not self.listas:
            raise ParseError(f"{self.where}: a name under no list: {forma(text)}")
        self.listas[-1].nomes.append(validar_nome(_celulas(rest), self.where))

    def conferir(self) -> None:
        """Check every number the page prints against the names read."""
        if len(self.regioes) != 1 or len(self.datas) != 1 or len(self.totais) != 1:
            raise ParseError(f"{self.where}: no single region, day and total over the elected")
        siglas = [lista.sigla for lista in self.listas]
        if self.por_contar or len(set(siglas)) != len(siglas):
            raise ParseError(f"{self.where}: a list without its number, or twice")
        for lista in self.listas:
            if len(lista.nomes) != lista.esperados:
                raise ParseError(
                    f"{self.where}: {len(lista.nomes)} names for the {lista.esperados} a list "
                    f"elected"
                )
        if sum(lista.esperados for lista in self.listas) > MAX_ELEITOS:
            raise ParseError(f"{self.where}: more elected than a region has")


def ler_livro(
    pages: Sequence[Sequence[tuple[str, ...]]], regiao: str, data_ato: date, origem: str
) -> tuple[list[ListaDeEleitos], int]:
    """Read the elected of one act of one region from the cells of the pages of the book.

    Also returns the number of elected the page prints for the whole region,
    which is not always the sum of those it prints for its lists.
    """
    found: list[_PaginaDoLivro] = []
    for number, lines in enumerate(pages, start=1):
        if not any(_CABECALHOS[2] in "".join(" ".join(line).split()) for line in lines):
            continue
        page = _PaginaDoLivro(f"{origem}#p{number}")
        for line in lines:
            page.linha(line)
        page.conferir()
        if page.regioes == [regiao] and page.datas == [data_ato]:
            found.append(page)
    if len(found) != 1:
        raise ParseError(f"{origem}: {len(found)} pages of the elected of {data_ato.isoformat()}")
    return found[0].listas, found[0].totais[0]
