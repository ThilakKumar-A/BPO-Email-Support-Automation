import asyncio
from typing import Any, Literal

import httpx
from pydantic import BaseModel, Field

from app.config import Settings

RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


class ChatMessage(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str


class OpenRouterRequest(BaseModel):
    messages: list[ChatMessage]
    model: str | None = None
    temperature: float = Field(default=0.2, ge=0, le=2)
    max_tokens: int | None = Field(default=None, gt=0)


def openrouter_headers(settings: Settings) -> dict[str, str]:
    headers = {
        "Authorization": f"Bearer {settings.openrouter_api_key}",
        "Content-Type": "application/json",
    }
    if settings.openrouter_site_url:
        headers["HTTP-Referer"] = settings.openrouter_site_url
    if settings.openrouter_app_name:
        headers["X-Title"] = settings.openrouter_app_name
    return headers


async def _post_with_retry(
    settings: Settings,
    url: str,
    payload: dict[str, Any],
    timeout: float,
) -> dict[str, Any]:
    last_error: Exception | None = None

    for attempt in range(settings.openrouter_max_retries):
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                response = await client.post(
                    url,
                    headers=openrouter_headers(settings),
                    json=payload,
                )
                response.raise_for_status()
                return response.json()
        except httpx.HTTPStatusError as exc:
            last_error = exc
            if exc.response.status_code not in RETRYABLE_STATUS_CODES:
                raise
        except httpx.RequestError as exc:
            last_error = exc

        if attempt + 1 < settings.openrouter_max_retries:
            delay = settings.openrouter_retry_backoff_seconds * (2**attempt)
            await asyncio.sleep(delay)

    assert last_error is not None
    raise last_error


async def create_chat_completion(settings: Settings, request: OpenRouterRequest) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "model": request.model or settings.openrouter_model,
        "messages": [message.model_dump() for message in request.messages],
        "temperature": request.temperature,
    }
    if request.max_tokens is not None:
        payload["max_tokens"] = request.max_tokens

    return await _post_with_retry(
        settings=settings,
        url=f"{settings.openrouter_base_url.rstrip('/')}/chat/completions",
        payload=payload,
        timeout=60,
    )


async def create_embeddings(settings: Settings, texts: list[str]) -> list[list[float]]:
    payload = {
        "model": settings.openrouter_embedding_model,
        "input": texts,
    }
    
    # Retry with exponential backoff for empty responses (rate limiting)
    last_error: Exception | None = None
    for attempt in range(settings.openrouter_max_retries):
        try:
            data = (
                await _post_with_retry(
                    settings=settings,
                    url=f"{settings.openrouter_base_url.rstrip('/')}/embeddings",
                    payload=payload,
                    timeout=120,
                )
            ).get("data", [])
            
            if data:
                data.sort(key=lambda item: item.get("index", 0))
                return [item["embedding"] for item in data]
            else:
                # Empty response - likely rate limited, retry with backoff
                last_error = ValueError("Embedding API returned empty data (likely rate limited)")
                if attempt + 1 < settings.openrouter_max_retries:
                    delay = settings.openrouter_retry_backoff_seconds * (2**attempt)
                    await asyncio.sleep(delay)
        except Exception as e:
            last_error = e
            raise
    
    raise last_error or ValueError("Embedding API returned no results after retries")
