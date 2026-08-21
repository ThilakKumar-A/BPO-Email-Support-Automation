import os
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.main import app


@pytest.fixture
def test_settings() -> Settings:
    return Settings(
        GOOGLE_CLIENT_ID="test-client-id",
        GOOGLE_CLIENT_SECRET="test-client-secret",
        GOOGLE_REFRESH_TOKEN="test-refresh-token",
        OPENROUTER_API_KEY="test-openrouter-key",
        SUPABASE_URL="https://test.supabase.co",
        SUPABASE_SERVICE_ROLE_KEY="test-service-role-key",
        SUPPORT_INBOX_EMAIL="support@example.com",
    )


@pytest.fixture
def client(test_settings: Settings) -> TestClient:
    get_settings.cache_clear()
    app.dependency_overrides[get_settings] = lambda: test_settings
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    get_settings.cache_clear()


@pytest.fixture
def sample_gmail_message() -> dict:
    return {
        "id": "msg-123",
        "threadId": "thread-456",
        "historyId": "789",
        "internalDate": "1700000000000",
        "snippet": "I need a refund for my order.",
        "labelIds": ["INBOX"],
        "payload": {
            "headers": [
                {"name": "From", "value": "customer@example.com"},
                {"name": "To", "value": "support@example.com"},
                {"name": "Subject", "value": "Refund request"},
                {"name": "Date", "value": "Mon, 1 Jan 2024 00:00:00 +0000"},
                {"name": "Message-ID", "value": "<abc@example.com>"},
            ],
            "mimeType": "text/plain",
            "body": {"data": "SSB3YW50IGEgcmVmdW5kLg=="},
        },
    }


@pytest.fixture
def parsed_email() -> dict:
    return {
        "id": "msg-123",
        "thread_id": "thread-456",
        "history_id": "789",
        "internal_date": "2023-11-14T22:13:20+00:00",
        "from": "customer@example.com",
        "to": "support@example.com",
        "subject": "Refund request",
        "date": "Mon, 1 Jan 2024 00:00:00 +0000",
        "message_id": "<abc@example.com>",
        "snippet": "I need a refund for my order.",
        "body": "I want a refund.",
        "label_ids": ["INBOX"],
    }
