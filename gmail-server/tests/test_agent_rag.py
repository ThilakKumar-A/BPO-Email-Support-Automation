import pytest

from app.agent import (
    AgentDecision,
    email_to_text,
    extract_json_object,
    normalize_decision,
)
from app.rag import decode_knowledge_file, split_text_by_period


def test_email_to_text(parsed_email):
    text = email_to_text(parsed_email)
    assert "customer@example.com" in text
    assert "Refund request" in text
    assert "I want a refund." in text


def test_email_to_text_uses_snippet_when_no_body():
    email = {"from": "a@b.com", "subject": "Hi", "date": "today", "snippet": "Short preview"}
    assert "Short preview" in email_to_text(email)


def test_extract_json_object_plain():
    payload = extract_json_object('{"category": "Refund Request", "confidence": 0.9}')
    assert payload["category"] == "Refund Request"
    assert payload["confidence"] == 0.9


def test_extract_json_object_with_surrounding_text():
    payload = extract_json_object('Here is the result:\n{"category": "Complaint", "confidence": 0.5}\nThanks.')
    assert payload["category"] == "Complaint"


def test_extract_json_object_raises_when_missing():
    with pytest.raises(ValueError, match="JSON object"):
        extract_json_object("no json here")


def test_normalize_decision_high_confidence():
    decision = normalize_decision(
        {
            "category": "Refund Request",
            "priority": "High",
            "sentiment": "Negative",
            "summary": "Customer wants refund.",
            "draft_reply": "We will process your refund.",
            "confidence": 0.95,
            "requires_human": False,
        },
        threshold=0.85,
        max_similarity=0.9,
    )
    assert decision.category == "Refund Request"
    assert decision.requires_human is False
    assert decision.confidence == 0.95


def test_normalize_decision_caps_confidence_without_knowledge():
    decision = normalize_decision(
        {
            "category": "Refund Request",
            "priority": "High",
            "sentiment": "Negative",
            "summary": "Summary",
            "draft_reply": "Reply",
            "confidence": 0.99,
            "requires_human": False,
        },
        threshold=0.85,
        max_similarity=0.0,
    )
    assert decision.confidence == 0.5
    assert decision.requires_human is True


def test_normalize_decision_caps_confidence_with_low_similarity():
    decision = normalize_decision(
        {
            "category": "Refund Request",
            "priority": "High",
            "sentiment": "Negative",
            "summary": "Summary",
            "draft_reply": "Reply",
            "confidence": 0.99,
            "requires_human": False,
        },
        threshold=0.85,
        max_similarity=0.5,
    )
    assert decision.confidence == 0.75


def test_normalize_decision_invalid_category_defaults():
    decision = normalize_decision(
        {
            "category": "Unknown Category",
            "priority": "High",
            "sentiment": "Negative",
            "summary": "Summary",
            "draft_reply": "Reply",
            "confidence": 0.9,
        },
        threshold=0.85,
        max_similarity=0.9,
    )
    assert decision.category == "General Question"


def test_split_text_by_period_basic():
    text = "First sentence. Second sentence. Third sentence. Fourth sentence."
    chunks = split_text_by_period(text, chunk_sentences=2, overlap_sentences=0)
    assert chunks == ["First sentence. Second sentence.", "Third sentence. Fourth sentence."]


def test_split_text_by_period_with_overlap():
    text = "One. Two. Three. Four. Five."
    chunks = split_text_by_period(text, chunk_sentences=2, overlap_sentences=1)
    assert len(chunks) >= 2
    assert "One. Two." in chunks[0]


def test_split_text_by_period_empty():
    assert split_text_by_period("   ", chunk_sentences=8, overlap_sentences=1) == []


def test_split_text_by_period_no_periods():
    chunks = split_text_by_period("single chunk without period", chunk_sentences=8, overlap_sentences=1)
    assert chunks == ["single chunk without period"]


def test_decode_knowledge_file_utf8():
    assert decode_knowledge_file("hello".encode("utf-8")) == "hello"


def test_decode_knowledge_file_utf8_bom():
    assert decode_knowledge_file("hello".encode("utf-8-sig")) == "hello"
