from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient


def test_health(client: TestClient):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_knowledge_upload_rejects_empty_file(client: TestClient):
    response = client.post(
        "/knowledge/files",
        files={"file": ("empty.txt", b"", "text/plain")},
    )
    assert response.status_code == 422
    assert "empty" in response.json()["detail"].lower()


def test_knowledge_upload_rejects_invalid_overlap(client: TestClient):
    response = client.post(
        "/knowledge/files?chunk_sentences=4&overlap_sentences=4",
        files={"file": ("knowledge.txt", b"Sentence one. Sentence two.", "text/plain")},
    )
    assert response.status_code == 422
    assert "overlap_sentences" in response.json()["detail"]


@patch("app.main.index_knowledge_file", new_callable=AsyncMock)
def test_knowledge_upload_success(mock_index: AsyncMock, client: TestClient):
    mock_index.return_value = {
        "file_id": str(uuid4()),
        "file_name": "knowledge.txt",
        "content_sha256": "abc123",
        "chunk_count": 2,
    }
    response = client.post(
        "/knowledge/files",
        files={"file": ("knowledge.txt", b"First sentence. Second sentence.", "text/plain")},
    )
    assert response.status_code == 200
    assert response.json()["chunk_count"] == 2
    mock_index.assert_awaited_once()


@patch("app.main.list_knowledge_files", new_callable=AsyncMock)
def test_list_knowledge_files(mock_list: AsyncMock, client: TestClient):
    mock_list.return_value = [{"id": "1", "file_name": "knowledge.txt"}]
    response = client.get("/knowledge/files")
    assert response.status_code == 200
    assert response.json()[0]["file_name"] == "knowledge.txt"


@patch("app.main.create_chat_completion", new_callable=AsyncMock)
def test_openrouter_chat(mock_chat: AsyncMock, client: TestClient):
    mock_chat.return_value = {"choices": [{"message": {"content": "Hello"}}]}
    response = client.post(
        "/openrouter/chat",
        json={"messages": [{"role": "user", "content": "Hi"}]},
    )
    assert response.status_code == 200
    assert response.json()["choices"][0]["message"]["content"] == "Hello"


@patch("app.main.answer_rag_query", new_callable=AsyncMock)
def test_rag_query(mock_rag: AsyncMock, client: TestClient):
    mock_rag.return_value = {"answer": "Refund policy is 30 days.", "matches": [], "completion": {}}
    response = client.post(
        "/rag/query",
        json={"question": "What is the refund policy?"},
    )
    assert response.status_code == 200
    assert "30 days" in response.json()["answer"]


@patch("app.main.list_latest_messages")
def test_gmail_latest(mock_latest, client: TestClient):
    mock_latest.return_value = {
        "mailbox_history_id": "100",
        "page_token": None,
        "next_page_token": None,
        "count": 1,
        "messages": [{"id": "msg-1", "subject": "Hello"}],
    }
    response = client.get("/gmail/latest?limit=1")
    assert response.status_code == 200
    assert response.json()["count"] == 1


@patch("app.main.list_message_history")
def test_gmail_history(mock_history, client: TestClient):
    mock_history.return_value = {
        "start_history_id": "100",
        "latest_history_id": "105",
        "count": 1,
        "messages": [{"id": "msg-2"}],
    }
    response = client.get("/gmail/history?start_history_id=100")
    assert response.status_code == 200
    assert response.json()["latest_history_id"] == "105"


@patch("app.main.process_support_email", new_callable=AsyncMock)
def test_agent_process_email(mock_process: AsyncMock, client: TestClient):
    mock_process.return_value = {
        "category": "Refund Request",
        "priority": "High",
        "sentiment": "Negative",
        "summary": "Refund needed",
        "draft_reply": "We will help.",
        "confidence": 0.9,
        "requires_human": False,
        "ticket_id": str(uuid4()),
        "action_taken": "drafted",
        "outbound_gmail_message_id": None,
    }
    response = client.post("/agent/process-email", json={"gmail_message_id": "msg-123"})
    assert response.status_code == 200
    assert response.json()["action_taken"] == "drafted"


@patch("app.main.list_support_tickets", new_callable=AsyncMock)
def test_agent_tickets(mock_list: AsyncMock, client: TestClient):
    mock_list.return_value = [{"id": str(uuid4()), "status": "escalated"}]
    response = client.get("/agent/tickets?status=escalated")
    assert response.status_code == 200
    assert response.json()[0]["status"] == "escalated"


@patch("app.main.record_human_feedback", new_callable=AsyncMock)
def test_agent_feedback(mock_feedback: AsyncMock, client: TestClient):
    ticket_id = uuid4()
    mock_feedback.return_value = {"id": 1, "corrected_reply": "Updated reply"}
    response = client.post(
        f"/agent/tickets/{ticket_id}/feedback",
        json={"corrected_reply": "Updated reply"},
    )
    assert response.status_code == 200
    assert response.json()["corrected_reply"] == "Updated reply"
