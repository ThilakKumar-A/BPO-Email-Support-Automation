import base64
import json
import os
from datetime import datetime, timezone
from email.header import decode_header, make_header
from email.message import EmailMessage
from typing import Any, Iterable

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from app.config import Settings

# Import IMAP alternative
try:
    from app.gmail_imap import (
        add_label_imap,
        get_message_imap,
        list_latest_messages_imap,
        send_reply_imap,
    )
    IMAP_AVAILABLE = True
except ImportError:
    IMAP_AVAILABLE = False

GMAIL_SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/gmail.modify",
]

TOKEN_FILE = "token.json"


class InvalidRefreshTokenError(Exception):
    """Raised when the refresh token is invalid or expired."""
    pass


def build_gmail_service(settings: Settings):
    """Build Gmail service with automatic token refresh and persistence."""
    credentials = None
    token_file = TOKEN_FILE
    
    # Try to load existing token from file
    if os.path.exists(token_file):
        try:
            with open(token_file, 'r') as f:
                token_data = json.load(f)
            
            # Check if the token matches current settings
            if (token_data.get('client_id') == settings.google_client_id and
                token_data.get('refresh_token')):
                credentials = Credentials.from_authorized_user_info(
                    token_data, 
                    GMAIL_SCOPES
                )
        except Exception as e:
            print(f"Error loading token file: {e}")
    
    # If no valid credentials, create from refresh token in settings
    if not credentials:
        credentials = Credentials(
            token=None,
            refresh_token=settings.google_refresh_token,
            token_uri=settings.google_token_uri,
            client_id=settings.google_client_id,
            client_secret=settings.google_client_secret,
            scopes=GMAIL_SCOPES,
        )
    
    # Refresh the token if expired
    if credentials.expired and credentials.refresh_token:
        try:
            credentials.refresh(Request())
            print("Token refreshed successfully")
        except Exception as e:
            print(f"Error refreshing token: {e}")
            raise InvalidRefreshTokenError(
                f"Failed to refresh token: {e}. "
                "Please regenerate by running: python get_refresh_token.py"
            ) from e
    
    # Save the token for future use (includes refreshed access token)
    token_data = {
        'token': credentials.token,
        'refresh_token': credentials.refresh_token,
        'token_uri': credentials.token_uri,
        'client_id': credentials.client_id,
        'client_secret': credentials.client_secret,
        'scopes': credentials.scopes,
        'expiry': credentials.expiry.isoformat() if credentials.expiry else None,
    }
    
    try:
        with open(token_file, 'w') as f:
            json.dump(token_data, f, indent=2)
        print(f"Token saved to {token_file}")
    except Exception as e:
        print(f"Error saving token file: {e}")
    
    return build("gmail", "v1", credentials=credentials, cache_discovery=False)


def validate_credentials(settings: Settings) -> None:
    """Validate that the refresh token is still valid."""
    try:
        service = build_gmail_service(settings)
        service.users().getProfile(userId=settings.gmail_user_id).execute()
    except HttpError as e:
        if e.resp.status == 401:
            raise InvalidRefreshTokenError(
                "Refresh token is invalid or expired. "
                "Please regenerate it by running: python get_refresh_token.py"
            ) from e
        raise
    except Exception as e:
        if "invalid_scope" in str(e) or "RefreshError" in str(type(e)):
            raise InvalidRefreshTokenError(
                "Refresh token has invalid scope. "
                "Please regenerate it by running: python get_refresh_token.py"
            ) from e
        raise


def decode_mime_header(value: str | None) -> str | None:
    if not value:
        return None
    return str(make_header(decode_header(value)))


def headers_by_name(headers: Iterable[dict[str, str]]) -> dict[str, str]:
    return {header["name"].lower(): header.get("value", "") for header in headers}


def decode_body_part(part: dict[str, Any]) -> str | None:
    data = part.get("body", {}).get("data")
    if not data:
        return None
    padded = data + "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(padded.encode("utf-8")).decode("utf-8", errors="replace")


def walk_parts(payload: dict[str, Any]) -> Iterable[dict[str, Any]]:
    yield payload
    for part in payload.get("parts", []) or []:
        yield from walk_parts(part)


def extract_body(payload: dict[str, Any]) -> str | None:
    plain_text: str | None = None
    html_text: str | None = None

    for part in walk_parts(payload):
        mime_type = part.get("mimeType")
        body = decode_body_part(part)
        if not body:
            continue
        if mime_type == "text/plain" and plain_text is None:
            plain_text = body
        elif mime_type == "text/html" and html_text is None:
            html_text = body

    return plain_text or html_text


def parse_message(message: dict[str, Any]) -> dict[str, Any]:
    payload = message.get("payload", {})
    headers = headers_by_name(payload.get("headers", []))
    internal_date_ms = int(message.get("internalDate", "0"))
    internal_datetime = datetime.fromtimestamp(internal_date_ms / 1000, tz=timezone.utc)

    return {
        "id": message["id"],
        "thread_id": message.get("threadId"),
        "history_id": message.get("historyId"),
        "internal_date": internal_datetime.isoformat(),
        "from": decode_mime_header(headers.get("from")),
        "to": decode_mime_header(headers.get("to")),
        "subject": decode_mime_header(headers.get("subject")),
        "date": headers.get("date"),
        "message_id": headers.get("message-id"),
        "snippet": message.get("snippet"),
        "body": extract_body(payload),
        "label_ids": message.get("labelIds", []),
    }


def list_latest_messages(
    settings: Settings,
    limit: int = 2,
    page_token: str | None = None,
) -> dict[str, Any]:
    # Use IMAP if enabled
    if settings.gmail_use_imap and IMAP_AVAILABLE:
        return list_latest_messages_imap(settings=settings, limit=limit)
    
    # Otherwise use OAuth
    validate_credentials(settings)
    service = build_gmail_service(settings)
    user_id = settings.gmail_user_id

    profile = service.users().getProfile(userId=user_id).execute()
    list_kwargs: dict[str, Any] = {
        "userId": user_id,
        "maxResults": limit,
        "includeSpamTrash": False,
    }
    if page_token:
        list_kwargs["pageToken"] = page_token

    response = (
        service.users()
        .messages()
        .list(**list_kwargs)
        .execute()
    )

    ids = [item["id"] for item in response.get("messages", [])]
    messages = []
    for message_id in ids:
        message = (
            service.users()
            .messages()
            .get(userId=user_id, id=message_id, format="full")
            .execute()
        )
        messages.append(parse_message(message))

    messages.sort(key=lambda item: item["internal_date"], reverse=True)

    return {
        "mailbox_history_id": profile.get("historyId"),
        "page_token": page_token,
        "next_page_token": response.get("nextPageToken"),
        "count": len(messages),
        "messages": messages,
    }


def get_message(settings: Settings, message_id: str) -> dict[str, Any]:
    # Use IMAP if enabled
    if settings.gmail_use_imap and IMAP_AVAILABLE:
        return get_message_imap(settings=settings, message_id=message_id)
    
    # Otherwise use OAuth
    validate_credentials(settings)
    service = build_gmail_service(settings)
    message = (
        service.users()
        .messages()
        .get(userId=settings.gmail_user_id, id=message_id, format="full")
        .execute()
    )
    return parse_message(message)


def send_reply(settings: Settings, original: dict[str, Any], reply_body: str) -> dict[str, Any]:
    # Use IMAP if enabled
    if settings.gmail_use_imap and IMAP_AVAILABLE:
        return send_reply_imap(settings=settings, original=original, reply_body=reply_body)
    
    # Otherwise use OAuth
    validate_credentials(settings)
    sender = settings.support_inbox_email or settings.gmail_user_id
    subject = original.get("subject") or ""
    if not subject.lower().startswith("re:"):
        subject = f"Re: {subject}"

    message = EmailMessage()
    message["To"] = original["from"]
    message["From"] = sender
    message["Subject"] = subject
    if original.get("message_id"):
        message["In-Reply-To"] = original["message_id"]
        message["References"] = original["message_id"]
    message.set_content(reply_body)

    raw = base64.urlsafe_b64encode(message.as_bytes()).decode("utf-8")
    service = build_gmail_service(settings)
    body: dict[str, Any] = {"raw": raw}
    if original.get("thread_id"):
        body["threadId"] = original["thread_id"]

    return (
        service.users()
        .messages()
        .send(userId=settings.gmail_user_id, body=body)
        .execute()
    )


def ensure_label(settings: Settings, label_name: str) -> str:
    validate_credentials(settings)
    service = build_gmail_service(settings)
    labels = service.users().labels().list(userId=settings.gmail_user_id).execute().get("labels", [])
    for label in labels:
        if label.get("name") == label_name:
            return label["id"]

    created = (
        service.users()
        .labels()
        .create(
            userId=settings.gmail_user_id,
            body={
                "name": label_name,
                "labelListVisibility": "labelShow",
                "messageListVisibility": "show",
            },
        )
        .execute()
    )
    return created["id"]


def add_label(settings: Settings, message_id: str, label_name: str) -> None:
    # Use IMAP if enabled
    if settings.gmail_use_imap and IMAP_AVAILABLE:
        return add_label_imap(settings=settings, message_id=message_id, label_name=label_name)
    
    # Otherwise use OAuth
    service = build_gmail_service(settings)
    label_id = ensure_label(settings, label_name)
    (
        service.users()
        .messages()
        .modify(
            userId=settings.gmail_user_id,
            id=message_id,
            body={"addLabelIds": [label_id]},
        )
        .execute()
    )


def list_message_history(settings: Settings, start_history_id: str) -> dict[str, Any]:
    validate_credentials(settings)
    service = build_gmail_service(settings)
    user_id = settings.gmail_user_id
    page_token: str | None = None
    added_message_ids: list[str] = []

    while True:
        history_kwargs: dict[str, Any] = {
            "userId": user_id,
            "startHistoryId": start_history_id,
            "historyTypes": ["messageAdded"],
        }
        if page_token:
            history_kwargs["pageToken"] = page_token

        request = (
            service.users()
            .history()
            .list(**history_kwargs)
        )
        response = request.execute()

        for history in response.get("history", []):
            for added in history.get("messagesAdded", []):
                message_id = added.get("message", {}).get("id")
                if message_id and message_id not in added_message_ids:
                    added_message_ids.append(message_id)

        page_token = response.get("nextPageToken")
        if not page_token:
            latest_history_id = response.get("historyId")
            break

    messages = []
    for message_id in added_message_ids:
        message = (
            service.users()
            .messages()
            .get(userId=user_id, id=message_id, format="full")
            .execute()
        )
        messages.append(parse_message(message))

    messages.sort(key=lambda item: item["internal_date"])

    return {
        "start_history_id": start_history_id,
        "latest_history_id": latest_history_id,
        "count": len(messages),
        "messages": messages,
    }
