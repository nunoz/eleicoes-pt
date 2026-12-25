"""The acts the pipeline knows how to build, and what each is expected to cover."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date


@dataclass(frozen=True, slots=True)
class Orgao:
    """One elected organ, and the levels at which its results mean something."""

    sigla: str
    nome: str
    cobre: tuple[str, ...]  # levels whose number of territories is a control total
    elege: tuple[str, ...]  # levels at which seats are allotted
    regiao: str | None = None  # the region a regional organ belongs to


_MUNICIPAL, _CIRCULOS = ("concelho",), ("distrito", "regiao")
_LOCAL = ("concelho", "freguesia")
ORGAOS: dict[str, Orgao] = {
    orgao.sigla: orgao
    for orgao in (
        Orgao("CM", "Câmara Municipal", _MUNICIPAL, _MUNICIPAL),
        Orgao("AM", "Assembleia Municipal", _MUNICIPAL, _MUNICIPAL),
        Orgao("AF", "Assembleia de Freguesia", ("freguesia",), ("freguesia",)),
        # The workbooks of these two give the islands as one region each; the
        # constituencies abroad are not in them.
        Orgao("AC", "Assembleia Constituinte", _LOCAL, _CIRCULOS),
        # From 2009 on the workbooks also give the two constituencies abroad,
        # printed with the continents.
        Orgao("AR", "Assembleia da República", _LOCAL, (*_CIRCULOS, "continente")),
        Orgao("PR", "Presidente da República", _LOCAL, ()),
        # A national referendum: answers instead of lists, and no seats.
        Orgao("REF", "Referendo nacional", _LOCAL, ()),
        # One national constituency: seats are allotted on the whole count.
        Orgao("PE", "Parlamento Europeu", _LOCAL, ("total",)),
        Orgao(
            "ALRAM",
            "Assembleia Legislativa da Região Autónoma da Madeira",
            _LOCAL,
            ("regiao",),
            regiao="PT-30",
        ),
        # Nine island constituencies and one of compensation, which the method
        # of the others does not describe.
        Orgao(
            "ALRAA",
            "Assembleia Legislativa da Região Autónoma dos Açores",
            _LOCAL,
            ("ilha",),
            regiao="PT-20",
        ),
    )
}


@dataclass(frozen=True, slots=True)
class Ato:
    """One electoral act. The expected counts are the control totals of its coverage."""

    ato_id: str
    tipo: str  # family of the act: "AL" (local elections), "AC", "AR", ...
    data: date
    designacao: str
    ambito: str
    concelhos: int  # concelhos in force at the act
    freguesias: int  # freguesias in force at the act
    territorio_ref: str  # role, in the "territorio" catalogue group, of the reference list
    territorio_data: date  # which of the dates of that list applies to the act
    orgaos: tuple[str, ...] = ("CM", "AM", "AF")
    leitor: str = "sgmai-al"  # layout of the SGMAI workbooks of the act
    # Territories for which the sources print one total over several constituencies.
    varios_circulos: tuple[str, ...] = ()
    # Codes of the concelhos the sources count and no official list has.
    concelhos_da_fonte: tuple[str, ...] = ()
    # Levels at which the act allots seats, where they are not those of its organs.
    elege: tuple[str, ...] = ()

    def elege_em(self, orgao: str) -> tuple[str, ...]:
        """Return the levels at which the act allots the seats of an organ."""
        return self.elege or ORGAOS[orgao].elege

    def esperado(self, nivel: str) -> int:
        """Return the number of territories the act has at a level it counts."""
        return {"concelho": self.concelhos, "freguesia": self.freguesias}[nivel]


MESES = (
    "janeiro",
    "fevereiro",
    "março",
    "abril",
    "maio",
    "junho",
    "julho",
    "agosto",
    "setembro",
    "outubro",
    "novembro",
    "dezembro",
)

# Local elections: date, concelhos, freguesias, date of the INE list used as reference.
# The reference is the first census list after the act: freguesias were created
# far more often than abolished, so that list holds nearly every territory of the
# act under the code the act used (ADR 0008). Before 2013 the counts are those of
# the national row of the SGMAI workbooks, the only total published for the act.
_LOCAIS = (
    (date(1976, 12, 12), 304, 4035, date(1981, 12, 31)),
    (date(1979, 12, 16), 305, 4042, date(1981, 12, 31)),
    (date(1982, 12, 12), 305, 4050, date(1991, 12, 31)),
    (date(1985, 12, 15), 305, 4138, date(1991, 12, 31)),
    (date(1989, 12, 17), 305, 4208, date(1991, 12, 31)),
    (date(1993, 12, 12), 305, 4221, date(2001, 12, 31)),
    (date(1997, 12, 14), 305, 4241, date(2001, 12, 31)),
    (date(2001, 12, 16), 308, 4252, date(2001, 12, 31)),
    (date(2005, 10, 9), 308, 4260, date(2011, 12, 31)),
    (date(2009, 10, 11), 308, 4260, date(2011, 12, 31)),
    (date(2013, 9, 29), 308, 3092, date(2021, 12, 31)),
    (date(2017, 10, 1), 308, 3092, date(2021, 12, 31)),
    (date(2021, 9, 26), 308, 3092, date(2021, 12, 31)),
    # The 2025 revision of the INE list is a file of its own, in force on 15 March 2025.
    (date(2025, 10, 12), 308, 3259, date(2025, 3, 15)),
)


def _local(dia: date, concelhos: int, freguesias: int, referencia: date) -> Ato:
    return Ato(
        ato_id=f"al-{dia.isoformat()}",
        tipo="AL",
        data=dia,
        designacao=f"Eleições autárquicas de {dia.day} de {MESES[dia.month - 1]} de {dia.year}",
        ambito="nacional",
        concelhos=concelhos,
        freguesias=freguesias,
        territorio_ref="ine-2025" if referencia.year == 2025 else "ine-1960-2021",
        territorio_data=referencia,
    )


# Assembleia Constituinte and Assembleia da República until 1999, from the workbooks
# with one row type per level. The counts are the rows each workbook prints for
# territories that existed at the act.
_PARLAMENTO = (
    ("AC", date(1975, 4, 25), 304, 4029, date(1981, 12, 31)),
    ("AR", date(1976, 4, 25), 304, 4031, date(1981, 12, 31)),
    ("AR", date(1979, 12, 2), 305, 4042, date(1981, 12, 31)),
    ("AR", date(1980, 10, 5), 305, 4042, date(1981, 12, 31)),
    ("AR", date(1983, 4, 25), 305, 4050, date(1991, 12, 31)),
    ("AR", date(1985, 10, 6), 305, 4095, date(1991, 12, 31)),
    ("AR", date(1987, 7, 19), 305, 4161, date(1991, 12, 31)),
    ("AR", date(1991, 10, 6), 305, 4208, date(1991, 12, 31)),
    ("AR", date(1995, 10, 1), 305, 4221, date(2001, 12, 31)),
    ("AR", date(1999, 10, 10), 308, 4241, date(2001, 12, 31)),
)


# Until the electoral law of 1979 (Lei n.º 14/79) the constituencies were the
# districts, and the Azores had three: Angra do Heroísmo, Horta and Ponta Delgada.
# The workbooks print one row for the region.
_TRES_CIRCULOS_NOS_ACORES = date(1979, 1, 1)


def _parlamento(tipo: str, dia: date, concelhos: int, freguesias: int, referencia: date) -> Ato:
    quando = f"{dia.day} de {MESES[dia.month - 1]} de {dia.year}"
    return Ato(
        ato_id=f"{tipo.lower()}-{dia.isoformat()}",
        tipo=tipo,
        data=dia,
        designacao=f"Eleição da {ORGAOS[tipo].nome} de {quando}",
        ambito="nacional",
        concelhos=concelhos,
        freguesias=freguesias,
        territorio_ref="ine-1960-2021",
        territorio_data=referencia,
        orgaos=(tipo,),
        leitor="sgmai-ar",
        varios_circulos=("PT-20",) if dia < _TRES_CIRCULOS_NOS_ACORES else (),
    )


# Presidential elections; a second round is an act of its own. The counts are the
# rows of each workbook for territories that existed at the act.
_PRESIDENCIAIS = (
    (date(1976, 6, 27), "", 305, 4032, date(1981, 12, 31)),
    (date(1980, 12, 7), "", 305, 4042, date(1981, 12, 31)),
    (date(1986, 1, 26), "primeira volta", 305, 4140, date(1991, 12, 31)),
    (date(1986, 2, 16), "segunda volta", 305, 4138, date(1991, 12, 31)),
    (date(1991, 1, 13), "", 305, 4208, date(1991, 12, 31)),
    (date(1996, 1, 14), "", 305, 4221, date(2001, 12, 31)),
    (date(2001, 1, 14), "", 308, 4241, date(2001, 12, 31)),
    (date(2006, 1, 22), "", 308, 4260, date(2011, 12, 31)),
    (date(2011, 1, 23), "", 308, 4260, date(2011, 12, 31)),
    (date(2016, 1, 24), "", 308, 3092, date(2021, 12, 31)),
    (date(2021, 1, 24), "", 308, 3092, date(2021, 12, 31)),
    (date(2026, 1, 18), "primeira volta", 308, 3259, date(2025, 3, 15)),
    (date(2026, 2, 8), "segunda volta", 308, 3259, date(2025, 3, 15)),
)


# Macau voted in 1976 and is printed as a concelho of the district of Lisboa.
_FORA_DA_LISTA = {date(1976, 6, 27): ("119900",)}


_D2011, _D2021 = date(2011, 12, 31), date(2021, 12, 31)
# Acts read from the workbooks with one column per list: (organ, date, concelhos,
# freguesias, date of the reference list).
_LARGOS = (
    ("AR", date(2002, 3, 17), 308, 4252, _D2011),
    ("AR", date(2005, 2, 20), 308, 4252, _D2011),
    ("AR", date(2009, 9, 27), 308, 4260, _D2011),
    ("AR", date(2011, 6, 5), 308, 4260, _D2011),
    ("AR", date(2015, 10, 4), 308, 3092, _D2021),
    ("AR", date(2019, 10, 6), 308, 3092, _D2021),
    ("AR", date(2022, 1, 30), 308, 3092, _D2021),
    ("AR", date(2024, 3, 10), 308, 3092, _D2021),
    ("AR", date(2025, 5, 18), 308, 3092, _D2021),
    ("PE", date(2004, 6, 13), 308, 4252, _D2011),
    ("PE", date(2009, 6, 7), 308, 4260, _D2011),
    ("PE", date(2014, 5, 25), 308, 3092, _D2021),
    ("PE", date(2019, 5, 26), 308, 3092, _D2021),
    ("PE", date(2024, 6, 9), 308, 3092, _D2021),
    ("ALRAM", date(2007, 5, 6), 11, 54, _D2011),
    ("ALRAM", date(2011, 10, 9), 11, 54, _D2011),
    ("ALRAM", date(2015, 3, 29), 11, 54, _D2021),
    ("ALRAM", date(2019, 9, 22), 11, 54, _D2021),
    ("ALRAM", date(2023, 9, 24), 11, 54, _D2021),
    ("ALRAM", date(2024, 5, 26), 11, 54, _D2021),
    ("ALRAM", date(2025, 3, 23), 11, 54, _D2021),
    ("ALRAA", date(2024, 2, 4), 19, 156, _D2021),
)
_DESIGNACAO = {
    "PR": "Eleição do Presidente da República",
    "AR": "Eleição da Assembleia da República",
    "PE": "Eleição dos deputados ao Parlamento Europeu eleitos em Portugal",
    "REF": "Referendo nacional",
    "ALRAM": "Eleição da Assembleia Legislativa da Região Autónoma da Madeira",
    "ALRAA": "Eleição da Assembleia Legislativa da Região Autónoma dos Açores",
}
_AMBITO = {"ALRAM": "regional-madeira", "ALRAA": "regional-acores"}


def _largo(
    orgao: str, dia: date, concelhos: int, freguesias: int, referencia: date, volta: str = ""
) -> Ato:
    quando = f"{dia.day} de {MESES[dia.month - 1]} de {dia.year}"
    return Ato(
        ato_id=f"{orgao.lower()}-{dia.isoformat()}",
        tipo=orgao,
        data=dia,
        designacao=f"{_DESIGNACAO[orgao]} de {quando}" + (f" ({volta})" if volta else ""),
        ambito=_AMBITO.get(orgao, "nacional"),
        concelhos=concelhos,
        freguesias=freguesias,
        territorio_ref="ine-2025" if referencia.year == 2025 else "ine-1960-2021",
        territorio_data=referencia,
        orgaos=(orgao,),
        leitor="sgmai-largo",
        concelhos_da_fonte=_FORA_DA_LISTA.get(dia, ()) if orgao == "PR" else (),
    )


# European elections read from the archives of fixed-width text: (date, concelhos,
# freguesias, date of the reference list). The counts are the records of each
# archive for territories that existed at the act.
_TEXTOS = (
    (date(1987, 7, 19), 305, 4161, date(1991, 12, 31)),
    (date(1989, 6, 18), 305, 4183, date(1991, 12, 31)),
    (date(1994, 6, 12), 305, 4221, date(2001, 12, 31)),
    (date(1999, 6, 13), 308, 4241, date(2001, 12, 31)),
)


def _texto(dia: date, concelhos: int, freguesias: int, referencia: date) -> Ato:
    ato = _largo("PE", dia, concelhos, freguesias, referencia)
    return replace(ato, leitor="sgmai-texto")


# National referendums read from the pages of a results site, as the acts above.
# The official maps of 1998 give the country alone: those acts have no territory
# below it.
_REFERENDOS = (
    (date(1998, 6, 28), 0, 0, date(2001, 12, 31)),
    (date(1998, 11, 8), 0, 0, date(2001, 12, 31)),
    (date(2007, 2, 11), 308, 4260, date(2011, 12, 31)),
)


def _referendo(dia: date, concelhos: int, freguesias: int, referencia: date) -> Ato:
    ato = _largo("REF", dia, concelhos, freguesias, referencia)
    return replace(ato, leitor="sgmai-referendo")


# Regional elections read from the official maps of the CNE: (organ, date, date
# of the reference list). The maps of the Açores give the islands, which are the
# constituencies, and nothing below them. Those of Madeira give the eleven
# concelhos, which were its constituencies until the single one of 2007.
_D2001 = date(2001, 12, 31)
_MAPAS_REGIONAIS = (
    ("ALRAA", date(1996, 10, 13), _D2001),
    ("ALRAA", date(2000, 10, 15), _D2001),
    ("ALRAA", date(2004, 10, 17), _D2011),
    ("ALRAA", date(2008, 10, 19), _D2011),
    ("ALRAA", date(2012, 10, 14), _D2021),
    ("ALRAA", date(2016, 10, 16), _D2021),
    ("ALRAA", date(2020, 10, 25), _D2021),
    ("ALRAM", date(1996, 10, 13), _D2001),
    ("ALRAM", date(2000, 10, 15), _D2001),
    ("ALRAM", date(2004, 10, 17), _D2011),
)
# The same elections before 1996, read from the book of the CNE on the regional
# elections of 1976 to 1996: the same constituencies, six acts on each page.
_D1981, _D1991 = date(1981, 12, 31), date(1991, 12, 31)
_LIVRO_REGIONAL = tuple(
    (orgao, dia, referencia)
    for orgao in ("ALRAA", "ALRAM")
    for dia, referencia in (
        (date(1976, 6, 27), _D1981),
        (date(1980, 10, 5), _D1981),
        (date(1984, 10, 14), _D1991),
        (date(1988, 10, 9), _D1991),
        (date(1992, 10, 11), _D2001),
    )
)
_CONCELHOS_DA_MADEIRA = 11


def _mapa_regional(orgao: str, dia: date, referencia: date) -> Ato:
    madeira = orgao == "ALRAM"
    ato = _largo(orgao, dia, _CONCELHOS_DA_MADEIRA if madeira else 0, 0, referencia)
    return replace(ato, leitor="cne-mapa-regional", elege=("concelho",) if madeira else ())


def _livro_regional(orgao: str, dia: date, referencia: date) -> Ato:
    return replace(_mapa_regional(orgao, dia, referencia), leitor="cne-livro-regional")


def _presidencial(dia: date, volta: str, concelhos: int, freguesias: int, referencia: date) -> Ato:
    return _largo("PR", dia, concelhos, freguesias, referencia, volta)


ATOS: dict[str, Ato] = {
    ato.ato_id: ato
    for ato in (
        *(_local(*row) for row in _LOCAIS),
        *(_parlamento(*row) for row in _PARLAMENTO),
        *(_presidencial(*row) for row in _PRESIDENCIAIS),
        *(_largo(*row) for row in _LARGOS),
        *(_texto(*row) for row in _TEXTOS),
        *(_referendo(*row) for row in _REFERENDOS),
        *(_mapa_regional(*row) for row in _MAPAS_REGIONAIS),
        *(_livro_regional(*row) for row in _LIVRO_REGIONAL),
    )
}
