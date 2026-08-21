import base64
from datetime import datetime, timezone

from app.gmail import (
    decode_body_part,
    decode_mime_header,
    extract_body,
    headers_by_name,
    parse_message,
    send_reply,
)


def test_decode_mime_header_handles_none():
    assert decode_mime_header(None) is None


def test_decode_mime_header_decodes_encoded_words():
    assert decode_mime_header("=?UTF-8?B?SGVsbG8=?=") == "Hello"


def test_headers_by_name_lowercases_keys():
    headers = [{"name": "From", "value": "a@example.com"}, {"name": "Subject", "value": "Hi"}]
    assert headers_by_name(headers) == {"from": "a@example.com", "subject": "Hi"}


def test_decode_body_part_decodes_base64url():
    raw = base64.urlsafe_b64encode(b"plain body").decode("utf-8").rstrip("=")
    assert decode_body_part({"body": {"data": raw}}) == "plain body"


def test_extract_body_prefers_plain_text():
    plain = base64.urlsafe_b64encode(b"plain text").decode("utf-8").rstrip("=")
    html = base64.urlsafe_b64encode(b"<p>html</p>").decode("utf-8").rstrip("=")
    payload = {
        "mimeType": "multipart/alternative",
        "parts": [
            {"mimeType": "text/plain", "body": {"data": plain}},
            {"mimeType": "text/html", "body": {"data": html}},
        ],
    }
    assert extract_body(payload) == "plain text"


def test_extract_body_falls_back_to_html():
    html = base64.urlsafe_b64encode(b"<p>html only</p>").decode("utf-8").rstrip("=")
    payload = {"mimeType": "text/html", "body": {"data": html}}
    assert extract_body(payload) == "<p>html only</p>"


def test_parse_message_maps_core_fields():
    plain = base64.urlsafe_b64encode(b"Email body.").decode("utf-8").rstrip("=")
    internal_ms = int(datetime(2024, 1, 2, 3, 4, 5, tzinfo=timezone.utc).timestamp() * 1000)
    message = {
        "id": "msg-1",
        "threadId": "thread-1",
        "historyId": "100",
        "internalDate": str(internal_ms),
        "snippet": "Email body.",
        "labelIds": ["INBOX"],
        "payload": {
            "headers": [
                {"name": "From", "value": "customer@example.com"},
                {"name": "To", "value": "support@example.com"},
                {"name": "Subject", "value": "Refund please"},
                {"name": "Date", "value": "Tue, 2 Jan 2024 03:04:05 +0000"},
                {"name": "Message-ID", "value": "<abc@example.com>"},
            ],
            "mimeType": "text/plain",
            "body": {"data": plain},
        },
    }

    parsed = parse_message(message)
    assert parsed["id"] == "msg-1"
    assert parsed["thread_id"] == "thread-1"
    assert parsed["from"] == "customer@example.com"
    assert parsed["subject"] == "Refund please"
    assert parsed["body"] == "Email body."
    assert parsed["message_id"] == "<abc@example.com>"


def test_send_reply_builds_thread_headers(monkeypatch):
    captured: dict = {}

    class FakeMessages:
        def send(self, userId, body):
            captured["userId"] = userId
            captured["body"] = body
            return self

        def execute(self):
            return {"id": "sent-1"}

    class FakeUsers:
        def messages(self):
            return FakeMessages()

    class FakeService:
        def users(self):
            return FakeUsers()

    monkeypatch.setattr("app.gmail.build_gmail_service", lambda settings: FakeService())

    from app.config import Settings

    settings = Settings(
        GOOGLE_CLIENT_ID="id",
        GOOGLE_CLIENT_SECRET="secret",
        GOOGLE_REFRESH_TOKEN="token",
        OPENROUTER_API_KEY="key",
        SUPABASE_URL="https://test.supabase.co",
        SUPABASE_SERVICE_ROLE_KEY="service-key",
        SUPPORT_INBOX_EMAIL="support@example.com",
    )
    original = {
        "from": "customer@example.com",
        "subject": "Help",
        "message_id": "<orig@example.com>",
        "thread_id": "thread-1",
    }

    result = send_reply(settings, original, "Thanks for reaching out.")
    assert result["id"] == "sent-1"
    assert captured["body"]["threadId"] == "thread-1"
    assert "raw" in captured["body"]
