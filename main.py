"""Mémo — API FastAPI. Point d'entrée détecté par Vercel (variable `app`).

Sur Vercel, le dossier public/ est servi directement par le CDN.
En local, lance `uvicorn dev:app --reload` : dev.py ajoute les fichiers de public/.
"""

from __future__ import annotations

from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel, Field

from assistant import __version__
from assistant.cohere_client import CohereClient
from assistant.config import MEMORY_FILE, PUBLIC_DIR, load_settings
from assistant.engine import Assistant, load_memory
from assistant.grades import GradeError, Subject, compute_average, needed_grade
from assistant.ratelimit import RateLimiter
from assistant.retrieval import Entry

settings = load_settings()
memory = load_memory(MEMORY_FILE)
cohere = (
    CohereClient(settings.cohere_api_key, settings.chat_model, settings.rerank_model)
    if settings.cohere_api_key
    else None
)
assistant = Assistant(settings, memory, cohere)
limiter = RateLimiter(settings.max_requests_per_minute)

app = FastAPI(
    title="Mémo — assistant vocal étudiant",
    version=__version__,
    description="Assistant qui répond depuis sa mémoire, comprend les reformulations "
    "grâce à Cohere Rerank, rédige avec Cohere Chat et calcule les moyennes pondérées.",
)


# --------------------------------------------------------------------- schémas
class LearnedItem(BaseModel):
    question: str = Field(min_length=1, max_length=300)
    answer: str = Field(min_length=1, max_length=600)


class HistoryItem(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=600)


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=300)
    learned: list[LearnedItem] = Field(default_factory=list, max_length=200)
    history: list[HistoryItem] = Field(default_factory=list, max_length=12)


class ChatResponse(BaseModel):
    answer: str
    source: Literal["memory", "learned", "ai", "calc", "unknown"]
    method: Literal["exact", "lexical", "semantic", "generated", "rule", "none"]
    confidence: float | None = None
    matched_question: str | None = None
    needs_teaching: bool = False
    contexts: list[str] = Field(default_factory=list)
    notice: str | None = None


class SubjectIn(BaseModel):
    name: str = Field(default="", max_length=60)
    grade: float
    coef: float


class TargetIn(BaseModel):
    average: float
    remaining_coef: float


class AverageRequest(BaseModel):
    subjects: list[SubjectIn] = Field(max_length=40)
    scale: float = 20.0
    target: TargetIn | None = None


class TargetOut(BaseModel):
    needed: float
    reachable: bool
    already_secured: bool


class AverageResponse(BaseModel):
    average: float
    total_points: float
    total_coef: float
    subjects: int
    scale: float
    passed: bool
    mention: str
    target: TargetOut | None = None


# ---------------------------------------------------------------------- routes
def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "inconnu"


@app.get("/api/health")
def health() -> dict:
    return {
        "status": "ok",
        "version": __version__,
        "ai_enabled": assistant.ai_enabled,
        "chat_model": settings.chat_model if assistant.ai_enabled else None,
        "rerank_model": settings.rerank_model if assistant.ai_enabled else None,
        "memory_size": len(memory),
    }


@app.get("/api/suggestions")
def suggestions() -> dict:
    wanted = [
        "ça va",
        "qu'est-ce que le deep learning",
        "qu'est-ce qu'un algorithme",
        "comment l'ia est-elle entraînée",
    ]
    known = {entry.question for entry in memory}
    picks = [q for q in wanted if q in known] or [entry.question for entry in memory[:4]]
    return {"questions": picks + ["J'ai 15 coef 2 et 11 coef 3, quelle est ma moyenne ?"]}


@app.post("/api/chat", response_model=ChatResponse)
def chat(payload: ChatRequest, request: Request) -> ChatResponse:
    if not limiter.allow(_client_ip(request)):
        raise HTTPException(429, "Trop de questions en une minute. Réessaie dans un instant.")
    question = payload.question.strip()
    if not question:
        raise HTTPException(422, "La question est vide.")
    learned = [
        Entry(question=item.question.strip(), answer=item.answer.strip(), origin="learned")
        for item in payload.learned
        if item.question.strip() and item.answer.strip()
    ]
    history = [item.model_dump() for item in payload.history]
    result = assistant.answer(question, learned, history)
    return ChatResponse(
        answer=result.text,
        source=result.source,
        method=result.method,
        confidence=result.confidence,
        matched_question=result.matched_question,
        needs_teaching=result.needs_teaching,
        contexts=result.contexts,
        notice=result.notice,
    )


@app.post("/api/average", response_model=AverageResponse)
def average(payload: AverageRequest) -> AverageResponse:
    subjects = [Subject(grade=s.grade, coef=s.coef, name=s.name.strip()) for s in payload.subjects]
    try:
        result = compute_average(subjects, payload.scale)
        target = None
        if payload.target is not None:
            outcome = needed_grade(
                subjects, payload.target.average, payload.target.remaining_coef, payload.scale
            )
            target = TargetOut(**outcome.__dict__)
    except GradeError as exc:
        raise HTTPException(422, str(exc)) from exc
    return AverageResponse(**result.__dict__, target=target)


@app.exception_handler(HTTPException)
async def http_error(_: Request, exc: HTTPException) -> JSONResponse:
    return JSONResponse({"error": exc.detail}, status_code=exc.status_code)


@app.exception_handler(RequestValidationError)
async def validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
    field = ".".join(str(part) for part in exc.errors()[0].get("loc", [])[1:]) if exc.errors() else ""
    message = "Données invalides" + (f" ({field})." if field else ".")
    return JSONResponse({"error": message}, status_code=422)


@app.get("/", include_in_schema=False)
def home():
    index = PUBLIC_DIR / "index.html"
    if index.exists():
        return FileResponse(index)
    return RedirectResponse("/index.html")
