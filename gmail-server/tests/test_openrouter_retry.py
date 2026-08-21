from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from app.config import Settings
from app.openrouter import ChatMessage, OpenRouterRequest, create_chat_completion


@pytest.fixture
def openrouter_settings() -> Settings:
    return Settings(
        GOOGLE_CLIENT_ID="id",
        GOOGLE_CLIENT_SECRET="secret",
        GOOGLE_REFRESH_TOKEN="token",
        OPENROUTER_API_KEY="key",
        SUPABASE_URL="https://test.supabase.co",
        SUPABASE_SERVICE_ROLE_KEY="service-key",
        OPENROUTER_MAX_RETRIES=3,
        OPENROUTER_RETRY_BACKOFF_SECONDS=0.1,
    )


@pytest.mark.asyncio
@patch("app.openrouter.asyncio.sleep", new_callable=AsyncMock)
async def test_create_chat_completion_retries_transient_http_error(mock_sleep, openrouter_settings):
    success_response = MagicMock()
    success_response.raise_for_status = MagicMock()
    success_response.json.return_value = {"choices": [{"message": {"content": "ok"}}]}

    rate_limited = MagicMock()
    rate_limited.status_code = 429
    rate_limited.raise_for_status.side_effect = httpx.HTTPStatusError(
        "rate limited",
        request=MagicMock(),
        response=rate_limited,
    )

    with patch("app.openrouter.httpx.AsyncClient") as mock_client_cls:
        mock_client = AsyncMock()
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        mock_client.post = AsyncMock(side_effect=[rate_limited, success_response])
        mock_client_cls.return_value = mock_client

        result = await create_chat_completion(
            openrouter_settings,
            OpenRouterRequest(messages=[ChatMessage(role="user", content="Hi")]),
        )

    assert result["choices"][0]["message"]["content"] == "ok"
    assert mock_client.post.await_count == 2


@pytest.mark.asyncio
async def test_create_chat_completion_does_not_retry_client_error(openrouter_settings):
    bad_request = MagicMock()
    bad_request.status_code = 401
    bad_request.raise_for_status.side_effect = httpx.HTTPStatusError(
        "unauthorized",
        request=MagicMock(),
        response=bad_request,
    )

    with patch("app.openrouter.httpx.AsyncClient") as mock_client_cls:
        mock_client = AsyncMock()
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        mock_client.post = AsyncMock(return_value=bad_request)
        mock_client_cls.return_value = mock_client

        with pytest.raises(httpx.HTTPStatusError):
            await create_chat_completion(
                openrouter_settings,
                OpenRouterRequest(messages=[ChatMessage(role="user", content="Hi")]),
            )

    assert mock_client.post.await_count == 1
