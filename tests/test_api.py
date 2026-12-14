import json
import pytest

from app import app
from database import init_db
from nlp_model import invalidate_cache
from scraper import _is_allowed_url


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    db_file = tmp_path / "isolated_test.db"
    monkeypatch.setenv("UNIVERSITY_DB_PATH", str(db_file))
    invalidate_cache()
    app.config["TESTING"] = True

    with app.test_client() as test_client:
        with app.app_context():
            init_db()
        yield test_client


def test_home_and_admin_pages(client):
    assert client.get("/").status_code == 200
    assert client.get("/admin.html").status_code == 200


def test_health_endpoint(client):
    rv = client.get("/health")
    assert rv.status_code == 200
    data = rv.get_json()
    assert data["status"] == "ok"
    assert data["database"]["connected"] is True
    assert data["database"]["engine"] == "sqlite"
    assert data["database"]["intents"] >= 15
    assert "nlp" in data
    assert "features" in data


def test_chat_pure_greeting_and_farewell(client):
    rv_greet = client.post("/chat", json={"message": "hello"})
    assert rv_greet.status_code == 200
    greet_data = rv_greet.get_json()
    assert greet_data["intents"] == ["greeting"]
    assert greet_data["mode"] == "rule-based"

    rv_bye = client.post("/chat", json={"message": "goodbye"})
    assert rv_bye.status_code == 200
    bye_data = rv_bye.get_json()
    assert bye_data["intents"] == ["farewell"]
    assert bye_data["mode"] == "rule-based"


def test_chat_mixed_greeting_preserves_question(client):
    rv = client.post("/chat", json={"message": "Hello, what is the semester fee structure?"})
    assert rv.status_code == 200
    data = rv.get_json()
    assert "fees" in data["intents"]
    assert data["mode"] == "retrieval"
    assert "75,000" in data["responses"][0]
    assert len(data["sources"]) >= 1


def test_chat_input_validation(client):
    assert client.post("/chat", json={"message": "   "}).status_code == 400
    assert client.post("/chat", json={"message": "a" * 1001}).status_code == 400
    assert client.post("/chat", data="not-json", content_type="application/json").status_code == 400


def test_admin_login_security_states(client, monkeypatch):
    monkeypatch.setattr("app.ADMIN_PASSWORD", "")
    monkeypatch.setattr("app.JWT_SECRET", "")
    rv_disabled = client.post("/api/admin/login", json={"password": "any"})
    assert rv_disabled.status_code == 503

    monkeypatch.setattr("app.ADMIN_PASSWORD", "test-admin-password")
    monkeypatch.setattr("app.JWT_SECRET", "test-jwt-secret-at-least-32-bytes-long-for-hmac-sha256")
    assert client.post("/api/admin/login", json={"password": "wrong"}).status_code == 401

    rv_ok = client.post("/api/admin/login", json={"password": "test-admin-password"})
    assert rv_ok.status_code == 200
    assert "token" in rv_ok.get_json()


def test_malformed_auth_header_does_not_500(client, monkeypatch):
    monkeypatch.setattr("app.ADMIN_PASSWORD", "test-admin-password")
    monkeypatch.setattr("app.JWT_SECRET", "test-jwt-secret-at-least-32-bytes-long-for-hmac-sha256")
    assert client.get("/api/responses").status_code == 401
    assert client.get("/api/responses", headers={"Authorization": "Bearer"}).status_code == 401
    assert client.get("/api/responses", headers={"Authorization": "Basic abc"}).status_code == 401


def test_admin_crud_custom_intent_and_feedback(client, monkeypatch):
    monkeypatch.setattr("app.ADMIN_PASSWORD", "test-admin-password")
    monkeypatch.setattr("app.JWT_SECRET", "test-jwt-secret-at-least-32-bytes-long-for-hmac-sha256")

    token = client.post("/api/admin/login", json={"password": "test-admin-password"}).get_json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Create a custom intent and confirm student chat immediately retrieves it
    rv_add = client.post(
        "/api/responses",
        headers=headers,
        json={
            "intent": "convocation",
            "response": "Annual convocation ceremony updates are published on CUIMS.",
            "training_phrases": ["when is convocation", "degree ceremony date"],
        },
    )
    assert rv_add.status_code == 200

    rv_chat = client.post("/chat", json={"message": "When is the convocation ceremony?"})
    assert rv_chat.status_code == 200
    chat_data = rv_chat.get_json()
    assert "convocation" in chat_data["intents"]
    assert "CUIMS" in chat_data["responses"][0]

    # Submit valid & invalid feedback
    assert client.post("/api/feedback", json={"intent": "convocation", "is_helpful": 1, "query": "convocation"}).status_code == 200
    assert client.post("/api/feedback", json={"intent": "convocation", "is_helpful": 9}).status_code == 400

    stats = client.get("/api/admin/stats", headers=headers).get_json()
    assert any(s["intent"] == "convocation" and s["total"] == 1 and s["positive"] == 1 for s in stats)

    # Built-in fallback cannot be deleted; custom intent can
    assert client.delete("/api/responses/fallback", headers=headers).status_code == 400
    assert client.delete("/api/responses/convocation", headers=headers).status_code == 200


def test_scraper_url_allowlist():
    assert _is_allowed_url("https://www.cuchd.in/admissions/") is True
    assert _is_allowed_url("https://culib.cuchd.in/") is True
    assert _is_allowed_url("http://127.0.0.1:8000/admin") is False
    assert _is_allowed_url("https://169.254.169.254/latest/meta-data/") is False
    assert _is_allowed_url("https://example.com/") is False
