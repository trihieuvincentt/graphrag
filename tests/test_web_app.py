from fastapi.testclient import TestClient

import app as app_module
import graph_retrieve
import retrieval


client = TestClient(app_module.app)


def test_root_serves_web_ui_and_assets():
    response = client.get("/")

    assert response.status_code == 200
    assert "Trợ lý tri thức" in response.text
    assert client.get("/static/app.js").status_code == 200
    assert client.get("/static/style.css").status_code == 200


def test_chat_passes_message_and_mode_to_rag(monkeypatch):
    def fake_rag(message, mode, strategy):
        assert message == "Nhà Đường suy yếu vì sao?"
        assert mode == "search"
        assert strategy == "C"
        return {
            "reply": "Đoạn nguồn [c1].",
            "sources": [{"id": "c1", "breadcrumb": "Lịch sử Trung Quốc", "score": 0.9}],
            "matched_entities": ["entity-1"],
        }

    monkeypatch.setattr(app_module, "generate_rag_answer", fake_rag)
    response = client.post(
        "/api/chat",
        json={"message": "Nhà Đường suy yếu vì sao?", "mode": "search"},
    )

    assert response.status_code == 200
    assert response.json()["reply"] == "Đoạn nguồn [c1]."
    assert response.json()["sources"][0]["id"] == "c1"


def test_chat_rejects_blank_message():
    response = client.post("/api/chat", json={"message": "   "})

    assert response.status_code == 422


def test_chat_returns_service_error_when_rag_fails(monkeypatch):
    def broken_rag(message, mode):
        raise RuntimeError("provider unavailable")

    monkeypatch.setattr(app_module, "generate_rag_answer", broken_rag)
    response = client.post("/api/chat", json={"message": "Một câu hỏi"})

    assert response.status_code == 503
    assert response.json()["detail"].startswith("Pipeline RAG")


def test_search_mode_returns_retrieved_material_without_generation(monkeypatch):
    retrieved = {
        "facts": [{"fact": "relation"}],
        "chunks": [{"id": "c1", "breadcrumb": "Chương 1", "text": "Đoạn nguồn", "score": 0.8}],
        "matched_entities": ["entity-1"],
    }
    monkeypatch.setattr(retrieval, "retrieve", lambda message, strategy="C": retrieved)
    monkeypatch.setattr(graph_retrieve, "fact_line", lambda fact: "Quan hệ có dẫn chứng [c1].")
    monkeypatch.setattr(
        graph_retrieve,
        "generate_answer",
        lambda *args: (_ for _ in ()).throw(AssertionError("search mode must not generate")),
    )

    result = app_module.generate_rag_answer("Câu hỏi", "search")

    assert "Đoạn nguồn" in result["reply"]
    assert "Quan hệ có dẫn chứng" in result["reply"]
    assert result["sources"][0]["id"] == "c1"


def test_health_endpoint_reports_application_is_running():
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
