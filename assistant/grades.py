"""Calcul de moyenne pondérée par coefficients ou crédits."""

from __future__ import annotations

import re
from dataclasses import dataclass

MAX_SUBJECTS = 40


class GradeError(ValueError):
    """Données de notes invalides (message lisible par l'utilisateur)."""


@dataclass(frozen=True)
class Subject:
    grade: float
    coef: float
    name: str = ""


@dataclass(frozen=True)
class AverageResult:
    average: float
    total_points: float
    total_coef: float
    subjects: int
    scale: float
    passed: bool
    mention: str


def mention_for(average: float, scale: float = 20.0) -> str:
    on_twenty = average * 20.0 / scale
    if on_twenty >= 16:
        return "Très bien"
    if on_twenty >= 14:
        return "Bien"
    if on_twenty >= 12:
        return "Assez bien"
    if on_twenty >= 10:
        return "Passable"
    return "Insuffisant"


def compute_average(subjects: list[Subject], scale: float = 20.0) -> AverageResult:
    if scale <= 0:
        raise GradeError("Le barème doit être supérieur à 0.")
    if not subjects:
        raise GradeError("Ajoute au moins une matière.")
    if len(subjects) > MAX_SUBJECTS:
        raise GradeError(f"Maximum {MAX_SUBJECTS} matières.")
    for position, subject in enumerate(subjects, start=1):
        label = subject.name or f"Matière {position}"
        if not 0 <= subject.grade <= scale:
            raise GradeError(f"{label} : la note doit être comprise entre 0 et {scale:g}.")
        if subject.coef <= 0:
            raise GradeError(f"{label} : le coefficient doit être supérieur à 0.")

    total_points = sum(s.grade * s.coef for s in subjects)
    total_coef = sum(s.coef for s in subjects)
    average = total_points / total_coef
    return AverageResult(
        average=round(average, 2),
        total_points=round(total_points, 2),
        total_coef=round(total_coef, 2),
        subjects=len(subjects),
        scale=scale,
        passed=average >= scale / 2,
        mention=mention_for(average, scale),
    )


@dataclass(frozen=True)
class TargetResult:
    needed: float
    reachable: bool
    already_secured: bool


def needed_grade(
    subjects: list[Subject], target: float, remaining_coef: float, scale: float = 20.0
) -> TargetResult:
    """Note à obtenir sur les matières restantes pour atteindre la moyenne visée."""
    if remaining_coef <= 0:
        raise GradeError("Le coefficient restant doit être supérieur à 0.")
    if not 0 <= target <= scale:
        raise GradeError(f"La moyenne visée doit être comprise entre 0 et {scale:g}.")
    current = compute_average(subjects, scale)
    needed = (target * (current.total_coef + remaining_coef) - current.total_points) / remaining_coef
    return TargetResult(
        needed=round(max(needed, 0.0), 2),
        reachable=needed <= scale,
        already_secured=needed <= 0,
    )


# « 15 coef 2 », « 12,5 coefficient 3 », « 14 crédit 4 », « 9 (coef. 1,5) »
_PAIR = re.compile(
    r"(\d{1,3}(?:[.,]\d+)?)\s*(?:/\s*\d+\s*)?\(?\s*"
    r"(?:coef(?:ficient)?s?|cr[ée]dits?)\.?\s*(?:de\s+)?(\d{1,2}(?:[.,]\d+)?)",
    re.IGNORECASE,
)


def parse_grades(text: str) -> list[Subject]:
    """Extrait des couples note/coefficient d'une phrase dictée ou écrite."""
    found = []
    for grade, coef in _PAIR.findall(text):
        found.append(Subject(grade=float(grade.replace(",", ".")), coef=float(coef.replace(",", "."))))
    return found


def format_number(value: float) -> str:
    """Nombre à la française : 15.5 -> « 15,5 », 12.0 -> « 12 »."""
    return f"{value:.2f}".rstrip("0").rstrip(".").replace(".", ",")
