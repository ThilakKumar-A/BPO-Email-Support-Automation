from typing import Any
from urllib.parse import quote

import httpx

from app.config import Settings


def supabase_headers(settings: Settings, prefer: str | None = None) -> dict[str, str]:
    headers = {
        "apikey": settings.supabase_service_role_key,
        "Authorization": f"Bearer {settings.supabase_service_role_key}",
        "Content-Type": "application/json",
    }
    if prefer:
        headers["Prefer"] = prefer
    return headers


def rest_url(settings: Settings, table_or_rpc: str, query: str = "") -> str:
    suffix = f"?{query}" if query else ""
    return f"{settings.supabase_url.rstrip('/')}/rest/v1/{table_or_rpc}{suffix}"


def eq_filter(value: str) -> str:
    return f"eq.{quote(value, safe='')}"


async def supabase_get(settings: Settings, table: str, query: str = "") -> list[dict[str, Any]]:
    async with httpx.AsyncClient(timeout=60) as client:
        response = await client.get(rest_url(settings, table, query), headers=supabase_headers(settings))
        response.raise_for_status()
        return response.json()


async def supabase_insert(
    settings: Settings,
    table: str,
    payload: dict[str, Any] | list[dict[str, Any]],
    return_rows: bool = True,
) -> list[dict[str, Any]]:
    prefer = "return=representation" if return_rows else None
    async with httpx.AsyncClient(timeout=120) as client:
        response = await client.post(
            rest_url(settings, table),
            headers=supabase_headers(settings, prefer=prefer),
            json=payload,
        )
        response.raise_for_status()
        return response.json() if return_rows else []


async def supabase_patch(
    settings: Settings,
    table: str,
    query: str,
    payload: dict[str, Any],
) -> list[dict[str, Any]]:
    async with httpx.AsyncClient(timeout=60) as client:
        response = await client.patch(
            rest_url(settings, table, query),
            headers=supabase_headers(settings, prefer="return=representation"),
            json=payload,
        )
        response.raise_for_status()
        return response.json()


async def supabase_rpc(settings: Settings, name: str, payload: dict[str, Any]) -> list[dict[str, Any]]:
    async with httpx.AsyncClient(timeout=60) as client:
        response = await client.post(
            rest_url(settings, f"rpc/{name}"),
            headers=supabase_headers(settings),
            json=payload,
        )
        response.raise_for_status()
        return response.json()
