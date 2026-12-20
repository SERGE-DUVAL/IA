"""Configuration lue depuis les variables d'environnement.

Aucune clé n'est écrite dans le code : la clé Cohere est fournie par
l'hébergeur (Vercel) ou par un fichier .env local non versionné.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MEMORY_FILE = ROOT / "data" / "memoire.json"
PUBLIC_DIR = ROOT / "public"


def _float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, default))
    except ValueError:
        return default


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    cohere_api_key: str | None
    chat_model: str
    rerank_model: str
    # Score lexical à partir duquel on répond sans appeler l'IA.
    lexical_direct: float
    # Score lexical minimal pour proposer une réponse approchée (mode sans IA).
    lexical_fallback: float
    # Score Rerank à partir duquel la mémoire répond directement.
    rerank_direct: float
    # Score Rerank minimal pour donner un extrait comme contexte au modèle.
    rerank_context: float
    # Garde-fous pour protéger le quota gratuit.
    max_ai_calls_per_day: int
    max_requests_per_minute: int

    @property
    def ai_enabled(self) -> bool:
        return bool(self.cohere_api_key)


def load_settings() -> Settings:
    key = (os.getenv("COHERE_API_KEY") or "").strip() or None
    return Settings(
        cohere_api_key=key,
        chat_model=os.getenv("COHERE_CHAT_MODEL", "command-a-03-2025"),
        rerank_model=os.getenv("COHERE_RERANK_MODEL", "rerank-v3.5"),
        lexical_direct=_float("MEMO_LEXICAL_DIRECT", 0.82),
        lexical_fallback=_float("MEMO_LEXICAL_FALLBACK", 0.70),
        rerank_direct=_float("MEMO_RERANK_DIRECT", 0.85),
        rerank_context=_float("MEMO_RERANK_CONTEXT", 0.20),
        max_ai_calls_per_day=_int("MEMO_MAX_AI_CALLS_PER_DAY", 30),
        max_requests_per_minute=_int("MEMO_MAX_REQUESTS_PER_MINUTE", 12),
    )
