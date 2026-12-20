"""Tests du pipeline, avec une fausse API Cohere (aucun appel réseau)."""

import json

import httpx

from assistant.cohere_client import CohereClient
from assistant.config import MEMORY_FILE, load_settings
from assistant.engine import Assistant, DailyBudget, load_memory
from assistant.retrieval import Entry

MEMORY = load_memory(MEMORY_FILE)
SETTINGS = load_settings()


def fake_cohere(rerank_scores=None, chat_text="Lomé est la capitale du Togo.", status=200):
    """Construit un client Cohere branché sur un faux serveur. Retourne (client, appels)."""
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        calls.append((request.url.path, body))
        assert request.headers["authorization"] == "Bearer test-key"
        if status != 200:
            return httpx.Response(status, json={"message": "limite atteinte"})
        if request.url.path == "/v2/rerank":
            scores = rerank_scores or [(0, 0.05)]
            return httpx.Response(
                200, json={"results": [{"index": i, "relevance_score": s} for i, s in scores]}
            )
        return httpx.Response(
            200,
            json={
                "message": {
                    "role": "assistant",
                    "content": [
                        {"type": "thinking", "thinking": "réflexion interne"},
                        {"type": "text", "text": chat_text},
                    ],
                }
            },
        )

    client = CohereClient("test-key", "chat-model", "rerank-model", transport=httpx.MockTransport(handler))
    return client, calls


def test_known_question_is_answered_without_ai():
    client, calls = fake_cohere()
    answer = Assistant(SETTINGS, MEMORY, client).answer("tu vas comment")
    assert answer.source == "memory" and answer.method == "lexical"
    assert answer.matched_question == "comment tu vas"
    assert calls == []  # aucun quota consommé


def test_grades_are_computed_by_rule():
    answer = Assistant(SETTINGS, MEMORY).answer("J'ai 15 coef 2 et 11 coef 3, quelle est ma moyenne ?")
    assert answer.source == "calc"
    assert "12,6" in answer.text and "validé" in answer.text


def test_without_ai_unknown_question_asks_to_be_taught():
    answer = Assistant(SETTINGS, MEMORY).answer("quelle est la capitale du Togo")
    assert answer.source == "unknown" and answer.needs_teaching


def test_learned_answer_wins_over_base_memory():
    learned = [Entry("comment tu vas", "Au top, et toi ?", "learned")]
    answer = Assistant(SETTINGS, MEMORY).answer("comment tu vas", learned)
    assert answer.source == "learned" and answer.text == "Au top, et toi ?"


def test_semantic_match_answers_from_memory():
    # Rerank place en tête, avec un score élevé, une entrée sans mot commun.
    target = next(i for i, e in enumerate(MEMORY) if e.question == "comment ça va")
    client, calls = fake_cohere(rerank_scores=[(target, 0.97)])
    answer = Assistant(SETTINGS, MEMORY, client).answer("la forme ?")
    assert answer.source == "memory" and answer.method == "semantic"
    assert answer.text == MEMORY[target].answer
    assert [path for path, _ in calls] == ["/v2/rerank"]
    assert len(calls[0][1]["documents"]) == len(MEMORY)


def test_generation_uses_retrieved_context():
    client, calls = fake_cohere(rerank_scores=[(3, 0.4), (7, 0.1)])
    history = [{"role": "user", "content": "salut"}, {"role": "assistant", "content": "salut à toi"}]
    answer = Assistant(SETTINGS, MEMORY, client).answer("quelle est la capitale du Togo", history=history)
    assert answer.source == "ai" and answer.method == "generated"
    assert answer.text == "Lomé est la capitale du Togo."  # le bloc « thinking » est ignoré
    assert answer.contexts == [MEMORY[3].question]  # 0,1 est sous le seuil de contexte
    path, body = calls[-1]
    assert path == "/v2/chat"
    assert body["messages"][0]["role"] == "system"
    assert body["messages"][1:3] == history
    assert MEMORY[3].question in body["messages"][-1]["content"]


def test_ai_failure_falls_back_to_memory():
    client, _ = fake_cohere(status=429)
    assistant = Assistant(SETTINGS, MEMORY, client)
    approx = assistant.answer("salut ça va")
    assert approx.source == "memory" and "Quota" in approx.notice
    unknown = assistant.answer("quelle est la capitale du Togo")
    assert unknown.needs_teaching and unknown.notice


def test_daily_budget_stops_ai_calls():
    client, calls = fake_cohere()
    assistant = Assistant(SETTINGS, MEMORY, client)
    assistant.budget = DailyBudget(limit=2)
    assert assistant.answer("quelle est la capitale du Togo").source == "ai"
    second = assistant.answer("quelle est la capitale du Ghana")
    assert second.source == "unknown" and "Limite quotidienne" in second.notice
    assert len(calls) == 2  # rerank + chat de la première question seulement


def test_learned_answer_matches_a_reformulation():
    learned = [Entry("quelle est la capitale du Togo", "Lomé", "learned")]
    answer = Assistant(SETTINGS, MEMORY).answer("la capitale du Togo c'est quoi", learned)
    assert answer.source == "learned" and answer.text == "Lomé"
