"""The case of the names shown (ADR 0034), on made-up names."""

from __future__ import annotations

import pytest

from eleicoes_pt.nomes import nome_apresentado


@pytest.mark.parametrize(
    ("publicado", "apresentado"),
    [
        ("MARIA DA CONCEIÇÃO FICTÍCIA E SÁ", "Maria da Conceição Fictícia e Sá"),
        ("José Fictício INVENTADO", "José Fictício Inventado"),
        ("Ana Da Silva Dos Exemplos", "Ana da Silva dos Exemplos"),
        ("ana fictícia", "Ana Fictícia"),
        ("ÂNGELA ÓSCAR", "Ângela Óscar"),
        # Particles at either end, and initials, are words.
        ("DE FICTÍCIO DA", "De Fictício Da"),
        ("ANA E. M. FICTÍCIA", "Ana E. M. Fictícia"),
        # Hyphens, apostrophes and stops.
        ("RUI CORTE-REAL", "Rui Corte-Real"),
        ("RUI PÓS-DE-EXEMPLO", "Rui Pós-de-Exemplo"),
        ("RUI SANT'ANA O'EXEMPLO", "Rui Sant'Ana O'Exemplo"),
        ("RUI P.EXEMPLO", "Rui P.Exemplo"),
        ("RUI D'EXEMPLO", "Rui d'Exemplo"),
        ("RUI D’EXEMPLO SÁ", "Rui d’Exemplo Sá"),
        ("RUI D´EXEMPLO D`EXEMPLO", "Rui d´Exemplo d`Exemplo"),
        ("Rui D'Exemplo", "Rui d'Exemplo"),
        ("RUI D' EXEMPLO", "Rui d' Exemplo"),
        ("D'EXEMPLO RUI", "D'Exemplo Rui"),
        # A word that already mixes the two stays, and so does a misprint.
        ("Rui McExemplo", "Rui McExemplo"),
        ("MÁRI0 FICTÍCIO", "Mári0 Fictício"),
        ("RUI VAN EXEMPLO", "Rui Van Exemplo"),
        # Spaces and marks are the source's.
        ("RUI  FICTÍCIO;", "Rui  Fictício;"),
        ("PESSOA FICTICIA 0001", "Pessoa Ficticia 0001"),
        ("\ufb01ct\u00edcio RUI", "\ufb01ct\u00edcio Rui"),  # a ligature is not split
        # Not only a name.
        ("RUI FICTÍCIO (INDEPENDENTE)", "RUI FICTÍCIO (INDEPENDENTE)"),
        ("RUI FICTÍCIO A/B", "RUI FICTÍCIO A/B"),
        (" ".join(["PALAVRA"] * 12), " ".join(["PALAVRA"] * 12)),
        ("- 12", "- 12"),
        ("", ""),
    ],
)
def test_only_the_case_of_a_name_changes(publicado: str, apresentado: str) -> None:
    assert nome_apresentado(publicado) == apresentado
    assert nome_apresentado(apresentado) == apresentado
    assert apresentado.lower() == publicado.lower()
