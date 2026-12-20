import pytest
from fastapi.testclient import TestClient

import main
from assistant.ratelimit import RateLimiter


@pytest.fixture()
def client():
    main.limiter = RateLimiter(1000)
    return TestClient(main.app)


def test_health(client):
    data = client.get("/api/health").json()
    assert data["status"] == "ok" and data["memory_size"] > 100
    assert data["ai_enabled"] is False  # aucune clé dans l'environnement de test


def test_home_serves_the_page(client):
    response = client.get("/")
    assert response.status_code == 200 and "Mémo" in response.text


def test_dev_server_also_serves_static_files():
    import dev

    local = TestClient(dev.app)
    assert local.get("/styles.css").status_code == 200
    assert local.get("/app.js").status_code == 200
    assert local.get("/api/health").status_code == 200


def test_chat_answers_from_memory(client):
    data = client.post("/api/chat", json={"question": "tu vas comment"}).json()
    assert data["source"] == "memory" and data["matched_question"] == "comment tu vas"


def test_chat_uses_learned_answers(client):
    payload = {
        "question": "c'est quand les partiels ?",
        "learned": [{"question": "c'est quand les partiels", "answer": "En janvier."}],
    }
    data = client.post("/api/chat", json=payload).json()
    assert data == {**data, "source": "learned", "answer": "En janvier."}


def test_chat_validation(client):
    assert client.post("/api/chat", json={"question": ""}).status_code == 422
    too_long = client.post("/api/chat", json={"question": "a" * 301})
    assert too_long.status_code == 422 and "error" in too_long.json()


def test_chat_rate_limit(client):
    main.limiter = RateLimiter(2)
    statuses = [client.post("/api/chat", json={"question": "bonjour"}).status_code for _ in range(3)]
    assert statuses == [200, 200, 429]


def test_average(client):
    payload = {
        "subjects": [{"name": "Maths", "grade": 15, "coef": 2}, {"grade": 11, "coef": 3}],
        "target": {"average": 14, "remaining_coef": 2},
    }
    data = client.post("/api/average", json=payload).json()
    assert data["average"] == 12.6 and data["mention"] == "Assez bien"
    assert data["target"] == {"needed": 17.5, "reachable": True, "already_secured": False}


def test_average_errors_are_readable(client):
    response = client.post("/api/average", json={"subjects": [{"name": "Maths", "grade": 25, "coef": 2}]})
    assert response.status_code == 422
    assert response.json()["error"] == "Maths : la note doit être comprise entre 0 et 20."
    assert client.post("/api/average", json={"subjects": []}).status_code == 422


def test_rate_limiter_window():
    limiter = RateLimiter(2, window=60)
    assert limiter.allow("a", now=0) and limiter.allow("a", now=1)
    assert not limiter.allow("a", now=2)
    assert limiter.allow("b", now=2)
    assert limiter.allow("a", now=62)
