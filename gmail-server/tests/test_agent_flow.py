from unittest.mock import AsyncMock, patch

import pytest

from app.agent import FeedbackRequest, process_support_email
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
        SUPPORT_INBOX_EMAIL="support@example.com",
        AGENT_CONFIDENCE_THRESHOLD=0.85,
        AGENT_AUTO_REPLY_ENABLED=False,
    )


@pytest.mark.asyncio
@patch("app.agent.notify_crm", new_callable=AsyncMock)
@patch("app.agent.log_interaction", new_callable=AsyncMock)
@patch("app.agent.upsert_support_ticket", new_callable=AsyncMock)
@patch("app.agent.add_label")
@patch("app.agent.send_reply")
@patch("app.agent.classify_and_draft", new_callable=AsyncMock)
@patch("app.agent.get_message")
async def test_process_support_email_drafts_high_confidence(
    mock_get_message,
    mock_classify,
    mock_send_reply,
    mock_add_label,
    mock_upsert,
    mock_log,
    mock_notify,
    agent_settings,
    parsed_email,
):
    from app.agent import AgentDecision, ProcessEmailRequest

    mock_get_message.return_value = parsed_email
    decision = AgentDecision(
        category="Refund Request",
        priority="High",
        sentiment="Negative",
        summary="Needs refund",
        draft_reply="We will process your refund.",
        confidence=0.95,
        requires_human=False,
    )
    mock_classify.return_value = (decision, [], {"choices": []})
    mock_upsert.return_value = {"id": "ticket-1"}

    result = await process_support_email(
        agent_settings,
        ProcessEmailRequest(gmail_message_id="msg-123"),
    )

    assert result["action_taken"] == "drafted"
    assert result["requires_human"] is False
    mock_send_reply.assert_not_called()
    mock_add_label.assert_called_once_with(agent_settings, "msg-123", "AI Drafted")


@pytest.mark.asyncio
@patch("app.agent.notify_crm", new_callable=AsyncMock)
@patch("app.agent.log_interaction", new_callable=AsyncMock)
@patch("app.agent.upsert_support_ticket", new_callable=AsyncMock)
@patch("app.agent.add_label")
@patch("app.agent.send_reply")
@patch("app.agent.classify_and_draft", new_callable=AsyncMock)
@patch("app.agent.get_message")
async def test_process_support_email_escalates_low_confidence(
    mock_get_message,
    mock_classify,
    mock_send_reply,
    mock_add_label,
    mock_upsert,
    mock_log,
    mock_notify,
    agent_settings,
    parsed_email,
):
    from app.agent import AgentDecision, ProcessEmailRequest

    mock_get_message.return_value = parsed_email
    decision = AgentDecision(
        category="Complaint",
        priority="High",
        sentiment="Negative",
        summary="Angry customer",
        draft_reply="Sorry for the trouble.",
        confidence=0.4,
        requires_human=True,
    )
    mock_classify.return_value = (decision, [], {"choices": []})
    mock_upsert.return_value = {"id": "ticket-2"}

    result = await process_support_email(
        agent_settings,
        ProcessEmailRequest(gmail_message_id="msg-123"),
    )

    assert result["action_taken"] == "escalated"
    mock_add_label.assert_called_once_with(agent_settings, "msg-123", "Needs Human Review")


@pytest.mark.asyncio
@patch("app.agent.notify_crm", new_callable=AsyncMock)
@patch("app.agent.log_interaction", new_callable=AsyncMock)
@patch("app.agent.upsert_support_ticket", new_callable=AsyncMock)
@patch("app.agent.add_label")
@patch("app.agent.send_reply")
@patch("app.agent.classify_and_draft", new_callable=AsyncMock)
@patch("app.agent.get_message")
async def test_process_support_email_auto_replies_when_enabled(
    mock_get_message,
    mock_classify,
    mock_send_reply,
    mock_add_label,
    mock_upsert,
    mock_log,
    mock_notify,
    parsed_email,
):
    from app.agent import AgentDecision, ProcessEmailRequest

    settings = Settings(
        GOOGLE_CLIENT_ID="test-client-id",
        GOOGLE_CLIENT_SECRET="test-client-secret",
        GOOGLE_REFRESH_TOKEN="test-refresh-token",
        OPENROUTER_API_KEY="test-openrouter-key",
        SUPABASE_URL="https://test.supabase.co",
        SUPABASE_SERVICE_ROLE_KEY="test-service-role-key",
        AGENT_AUTO_REPLY_ENABLED=True,
    )
    mock_get_message.return_value = parsed_email
    decision = AgentDecision(
        category="General Question",
        priority="Low",
        sentiment="Neutral",
        summary="Simple question",
        draft_reply="Here is the answer.",
        confidence=0.95,
        requires_human=False,
    )
    mock_classify.return_value = (decision, [], {"choices": []})
    mock_send_reply.return_value = {"id": "sent-1"}
    mock_upsert.return_value = {"id": "ticket-3"}

    result = await process_support_email(
        settings,
        ProcessEmailRequest(gmail_message_id="msg-123"),
    )

    assert result["action_taken"] == "auto_replied"
    assert result["outbound_gmail_message_id"] == "sent-1"
    mock_send_reply.assert_called_once()
    mock_add_label.assert_called_once_with(settings, "msg-123", "AI Resolved")


@pytest.mark.asyncio
@patch("app.agent.list_latest_messages")
async def test_process_support_email_no_inbox_messages(mock_latest, agent_settings):
    from app.agent import ProcessEmailRequest

    mock_latest.return_value = {"messages": []}
    with pytest.raises(ValueError, match="No email found"):
        await process_support_email(agent_settings, ProcessEmailRequest())
