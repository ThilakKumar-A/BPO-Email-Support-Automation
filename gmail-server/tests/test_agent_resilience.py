from unittest.mock import AsyncMock, patch

import pytest

from app.agent import (
    classify_and_draft,
    escalation_fallback_decision,
    normalize_decision,
    parse_completion_content,
    process_support_email,
    validate_incoming_email,
)
from app.config import Settings


@pytest.fixture
def agent_settings() -> Settings:
    return Settings(
        GOOGLE_CLIENT_ID="test-client-id",
        GOOGLE_CLIENT_SECRET="test-client-secret",
        GOOGLE_REFRESH_TOKEN="test-refresh-token",
        OPENROUTER_API_KEY="test-openrouter-key",
        SUPABASE_URL="https://test.supabase.co",
        SUPABASE_SERVICE_ROLE_KEY="test-service-role-key",
        AGENT_LLM_PARSE_RETRIES=2,
    )


def test_validate_incoming_email_rejects_empty_body():
    with pytest.raises(ValueError, match="no readable body"):
        validate_incoming_email({"body": "   ", "snippet": ""})


def test_parse_completion_content_rejects_empty():
    with pytest.raises(ValueError, match="empty content"):
        parse_completion_content({"choices": [{"message": {"content": "  "}}]})


def test_normalize_decision_invalid_priority_and_sentiment():
    decision = normalize_decision(
        {
            "category": "Complaint",
            "priority": "Critical",
            "sentiment": "Angry",
            "summary": "Summary",
            "draft_reply": "Reply",
            "confidence": 0.9,
        },
        threshold=0.85,
        max_similarity=0.9,
    )
    assert decision.priority == "Medium"
    assert decision.sentiment == "Neutral"


def test_normalize_decision_empty_fields_force_escalation():
    decision = normalize_decision(
        {
            "category": "General Question",
            "priority": "Low",
            "sentiment": "Neutral",
            "summary": "",
            "draft_reply": "",
            "confidence": 0.99,
        },
        threshold=0.85,
        max_similarity=0.9,
    )
    assert decision.requires_human is True
    assert decision.summary
    assert decision.draft_reply


def test_escalation_fallback_decision():
    decision = escalation_fallback_decision(
        {"from": "a@example.com", "subject": "Help"},
        "invalid JSON",
    )
    assert decision.requires_human is True
    assert decision.confidence == 0.0


@pytest.mark.asyncio
@patch("app.agent.recent_learning_examples", new_callable=AsyncMock)
@patch("app.agent.match_chunks", new_callable=AsyncMock)
@patch("app.agent.create_chat_completion", new_callable=AsyncMock)
async def test_classify_and_draft_retries_invalid_json(
    mock_chat,
    mock_match,
    mock_learning,
    agent_settings,
    parsed_email,
):
    mock_match.return_value = []
    mock_learning.return_value = []
    mock_chat.side_effect = [
        {"choices": [{"message": {"content": "not json"}}]},
        {
            "choices": [
                {
                    "message": {
                        "content": (
                            '{"category":"Refund Request","priority":"High",'
                            '"sentiment":"Negative","summary":"Needs refund.",'
                            '"draft_reply":"We will help.","confidence":0.92,'
                            '"requires_human":false}'
                        )
                    }
                }
            ]
        },
    ]

    decision, _, _ = await classify_and_draft(agent_settings, parsed_email, top_k=5)

    assert decision.category == "Refund Request"
    assert mock_chat.await_count == 2


@pytest.mark.asyncio
@patch("app.agent.recent_learning_examples", new_callable=AsyncMock)
@patch("app.agent.match_chunks", new_callable=AsyncMock)
@patch("app.agent.create_chat_completion", new_callable=AsyncMock)
async def test_classify_and_draft_fallback_after_exhausted_retries(
    mock_chat,
    mock_match,
    mock_learning,
    agent_settings,
    parsed_email,
):
    mock_match.return_value = []
    mock_learning.return_value = []
    mock_chat.return_value = {"choices": [{"message": {"content": "still not json"}}]}

    decision, _, completion = await classify_and_draft(agent_settings, parsed_email, top_k=5)

    assert decision.requires_human is True
    assert decision.confidence == 0.0
    assert mock_chat.await_count == 2
    assert "Automatic escalation" in decision.summary


@pytest.mark.asyncio
@patch("app.agent.notify_crm", new_callable=AsyncMock)
@patch("app.agent.log_interaction", new_callable=AsyncMock)
@patch("app.agent.upsert_support_ticket", new_callable=AsyncMock)
@patch("app.agent.add_label")
@patch("app.agent.classify_and_draft", new_callable=AsyncMock)
@patch("app.agent.get_message")
async def test_process_support_email_logs_crm_failure(
    mock_get_message,
    mock_classify,
    mock_add_label,
    mock_upsert,
    mock_log,
    mock_notify,
    agent_settings,
    parsed_email,
):
    from app.agent import AgentDecision, ProcessEmailRequest

    mock_get_message.return_value = parsed_email
    mock_classify.return_value = (
        AgentDecision(
            category="General Question",
            priority="Low",
            sentiment="Neutral",
            summary="Question",
            draft_reply="Answer",
            confidence=0.95,
            requires_human=False,
        ),
        [],
        {},
    )
    mock_upsert.return_value = {"id": "ticket-1"}
    mock_notify.return_value = False

    await process_support_email(agent_settings, ProcessEmailRequest(gmail_message_id="msg-123"))

    event_types = [call.args[2] for call in mock_log.await_args_list]
    assert "crm_notify_failed" in event_types


@pytest.mark.asyncio
@patch("app.agent.get_message")
async def test_process_support_email_rejects_empty_email(mock_get_message, agent_settings):
    from app.agent import ProcessEmailRequest

    mock_get_message.return_value = {
        "id": "msg-empty",
        "from": "a@example.com",
        "subject": "Hi",
        "body": "",
        "snippet": "",
    }

    with pytest.raises(ValueError, match="no readable body"):
        await process_support_email(agent_settings, ProcessEmailRequest(gmail_message_id="msg-empty"))
