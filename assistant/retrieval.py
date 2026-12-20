"""Recherche locale dans la mémoire, sans appel réseau.

Chaque question est décrite par deux vecteurs :
- ses mots, pondérés par leur rareté (TF-IDF) ;
- ses trigrammes de caractères, qui tolèrent les fautes de frappe.

Le score final est un mélange des deux similarités cosinus. Cette étape
répond seule aux questions connues et sert de secours quand l'IA est absente.
"""

from __future__ import annotations

import difflib
import math
from collections import Counter
from dataclasses import dataclass

from .text import char_trigrams, normalize, words

WORD_WEIGHT = 0.65
CHAR_WEIGHT = 0.35
# Si la question contient un mot important absent de la mémoire (« Togo » dans
# « capitale du Togo »), une ressemblance de forme ne suffit pas : on pénalise.
UNKNOWN_WORD_PENALTY = 0.75
UNKNOWN_WORD_MIN_LENGTH = 4


@dataclass(frozen=True)
class Entry:
    question: str
    answer: str
    origin: str  # "memory" (base livrée) ou "learned" (apprise par l'utilisateur)


@dataclass(frozen=True)
class Match:
    entry: Entry
    score: float
    exact: bool = False


def _cosine(a: dict[str, float], norm_a: float, b: dict[str, float], norm_b: float) -> float:
    if not norm_a or not norm_b:
        return 0.0
    if len(a) > len(b):
        a, b = b, a
    dot = sum(weight * b.get(key, 0.0) for key, weight in a.items())
    return dot / (norm_a * norm_b)


def _norm(vector: dict[str, float]) -> float:
    return math.sqrt(sum(v * v for v in vector.values()))


class LexicalIndex:
    """Index en mémoire d'une liste de questions-réponses."""

    def __init__(self, entries: list[Entry]):
        self.entries = entries
        self._normalized = [normalize(e.question) for e in entries]
        doc_freq: Counter[str] = Counter()
        for text in self._normalized:
            doc_freq.update(set(words(text)))
        total = len(entries)
        self._idf = {w: math.log((total + 1) / (df + 1)) + 1.0 for w, df in doc_freq.items()}
        self._vocabulary = list(self._idf)
        self._default_idf = math.log(total + 1) + 1.0
        self._word_vecs = [self._word_vector(t) for t in self._normalized]
        self._char_vecs = [self._char_vector(t) for t in self._normalized]
        self._word_norms = [_norm(v) for v in self._word_vecs]
        self._char_norms = [_norm(v) for v in self._char_vecs]

    def __len__(self) -> int:
        return len(self.entries)

    def _word_vector(self, normalized: str) -> dict[str, float]:
        counts = Counter(words(normalized))
        return {w: c * self._idf.get(w, self._default_idf) for w, c in counts.items()}

    @staticmethod
    def _char_vector(normalized: str) -> dict[str, float]:
        return {g: float(c) for g, c in Counter(char_trigrams(normalized)).items()}

    def _resolve(self, normalized: str) -> tuple[list[str], bool]:
        """Corrige les fautes de frappe (« bonjours » -> « bonjour ») et signale
        les mots significatifs qui n'existent pas dans la mémoire."""
        tokens, unknown = [], False
        for word in words(normalized):
            if word in self._idf:
                tokens.append(word)
                continue
            close = difflib.get_close_matches(word, self._vocabulary, n=1, cutoff=0.8)
            if close:
                tokens.append(close[0])
            else:
                tokens.append(word)
                unknown = unknown or len(word) >= UNKNOWN_WORD_MIN_LENGTH
        return tokens, unknown

    def search(self, query: str, top_k: int = 5) -> list[Match]:
        normalized = normalize(query)
        if not normalized or not self.entries:
            return []
        tokens, has_unknown = self._resolve(normalized)
        q_words = self._word_vector(" ".join(tokens))
        q_chars = self._char_vector(normalized)
        q_word_norm, q_char_norm = _norm(q_words), _norm(q_chars)
        penalty = UNKNOWN_WORD_PENALTY if has_unknown else 1.0

        matches: list[Match] = []
        for i, entry in enumerate(self.entries):
            if self._normalized[i] == normalized:
                matches.append(Match(entry, 1.0, exact=True))
                continue
            score = WORD_WEIGHT * _cosine(
                q_words, q_word_norm, self._word_vecs[i], self._word_norms[i]
            ) + CHAR_WEIGHT * _cosine(q_chars, q_char_norm, self._char_vecs[i], self._char_norms[i])
            score *= penalty
            if score > 0.05:
                matches.append(Match(entry, round(score, 4)))
        matches.sort(key=lambda m: (m.score, m.entry.origin == "learned"), reverse=True)
        return matches[:top_k]
