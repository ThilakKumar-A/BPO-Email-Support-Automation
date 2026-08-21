import base64

from app.gmail import (
    decode_body_part,
    decode_mime_header,
    extract_body,
    headers_by_name,
    parse_message,
)


def test_decode_mime_header_none():
    assert decode_mime_header(None) is None


def test_decode_mime_header_plain():
    assert decode_mime_header("Hello World") == "Hello World"


def test_headers_by_name():
    headers = [{"name": "From", "value": "a@b.com"}, {"name": "Subject", "value": "Hi"}]
    assert headers_by_name(headers) == {"from": "a@b.com", "subject": "Hi"}


def test_decode_body_part():
    raw = base64.urlsafe_b64encode(b"Hello body").decode("utf-8")
    assert decode_body_part({"body": {"data": raw}}) == "Hello body"


def test_decode_body_part_missing_data():
    assert decode_body_part({"body": {}}) is None


def test_extract_body_prefers_plain_text():
    plain = base64.urlsafe_b64encode(b"plain text").decode("utf-8")
    html = base64.urlsafe_b64encode(b"<p>html</p>").decode("utf-8")
    payload = {
        "parts": [
            {"mimeType": "text/html", "body": {"data": html}},
            {"mimeType": "text/plain", "body": {"data": plain}},
        ]
    }
    assert extract_body(payload) == "plain text"


def test_extract_body_falls_back_to_html():
    html = base64.urlsafe_b64encode(b"<p>html only</p>").decode("utf-8")
    payload = {"parts": [{"mimeType": "text/html", "body": {"data": html}}]}
    assert extract_body(payload) == "<p>html only</p>"


def test_parse_message(sample_gmail_message):
    parsed = parse_message(sample_gmail_message)
    assert parsed["id"] == "msg-123"
    assert parsed["thread_id"] == "thread-456"
    assert parsed["from"] == "customer@example.com"
    assert parsed["subject"] == "Refund request"
    assert parsed["body"] == "I want a refund."
    assert parsed["message_id"] == "<abc@example.com>"
