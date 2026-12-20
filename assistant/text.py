"""Normalisation du texte français avant comparaison."""

from __future__ import annotations

import re
import unicodedata

_NON_WORD = re.compile(r"[^a-z0-9]+")


def normalize(text: str) -> str:
    """Minuscules, sans accents ni ponctuation, espaces simples.

    >>> normalize("  Ça va ?  ")
    'ca va'
    >>> normalize("Qu’est-ce que l'IA")
    'qu est ce que l ia'
    """
    text = unicodedata.normalize("NFD", text.lower())
    text = "".join(c for c in text if unicodedata.category(c) != "Mn")
    return _NON_WORD.sub(" ", text).strip()


def words(normalized: str) -> list[str]:
    return normalized.split()


def char_trigrams(normalized: str) -> list[str]:
    padded = f" {normalized} "
    return [padded[i : i + 3] for i in range(len(padded) - 2)]
