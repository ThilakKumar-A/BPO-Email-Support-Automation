"""
Gmail IMAP/SMTP implementation using App Passwords.
Alternative to OAuth refresh tokens for personal Gmail accounts.
"""

import base64
import email
import imaplib
import smtplib
from datetime import datetime, timezone
from email.header import decode_header, make_header
from email.message import EmailMessage
from typing import Any, Iterable

from app.config import Settings


def decode_mime_header(value: str | None) -> str | None:
    if not value:
        return None
    return str(make_header(decode_header(value)))


def parse_email_message(msg: email.message.Message) -> dict[str, Any]:
    """Parse an email message into a structured format."""
    headers = {k.lower(): v for k, v in msg.items()}
    
    # Get message ID
    message_id = headers.get('message-id', '')
    if message_id.startswith('<') and message_id.endswith('>'):
        message_id = message_id[1:-1]
    
    # Extract body
    body = None
    if msg.is_multipart():
        for part in msg.walk():
            content_type = part.get_content_type()
            if content_type == "text/plain" and body is None:
                body = part.get_payload(decode=True).decode('utf-8', errors='replace')
            elif content_type == "text/html" and body is None:
                body = part.get_payload(decode=True).decode('utf-8', errors='replace')
    else:
        body = msg.get_payload(decode=True).decode('utf-8', errors='replace')
    
    # Parse date
    date_str = headers.get('date', '')
    try:
        date_obj = email.utils.parsedate_to_datetime(date_str)
        internal_date = date_obj.astimezone(timezone.utc).isoformat()
    except:
        internal_date = datetime.now(timezone.utc).isoformat()
    
    return {
        'id': message_id,
        'thread_id': message_id,  # IMAP doesn't have thread IDs
        'history_id': str(int(datetime.now(timezone.utc).timestamp() * 1000)),
        'internal_date': internal_date,
        'from': decode_mime_header(headers.get('from')),
        'to': decode_mime_header(headers.get('to')),
        'subject': decode_mime_header(headers.get('subject')),
        'date': date_str,
        'message_id': message_id,
        'snippet': body[:200] if body else '',
        'body': body,
        'label_ids': [],
    }


def get_imap_connection(settings: Settings) -> imaplib.IMAP4_SSL:
    """Create and authenticate IMAP connection."""
    if not settings.gmail_app_password:
        raise ValueError("GMAIL_APP_PASSWORD not set in environment")
    
    if not settings.support_inbox_email:
        raise ValueError("SUPPORT_INBOX_EMAIL not set in environment")
    
    # Extract email address from SUPPORT_INBOX_EMAIL
    email_address = settings.support_inbox_email
    
    # Remove spaces from app password (Gmail app passwords have spaces for readability)
    app_password = settings.gmail_app_password.replace(' ', '')
    
    print(f"Attempting IMAP connection to {settings.gmail_imap_server}:{settings.gmail_imap_port}")
    print(f"Email address: {email_address}")
    print(f"App password length: {len(app_password)} (should be 16 characters)")
    
    if len(app_password) != 16:
        print(f"WARNING: App password should be 16 characters, got {len(app_password)}")
    
    conn = imaplib.IMAP4_SSL(settings.gmail_imap_server, settings.gmail_imap_port)
    try:
        conn.login(email_address, app_password)
        print("IMAP authentication successful")
    except Exception as e:
        print(f"IMAP authentication failed: {e}")
        print("Make sure:")
        print("1. 2FA is enabled on your Google account")
        print("2. App password is generated for 'Mail' on this device")
        print("3. Email address matches the account the app password was created for")
        raise
    conn.select('INBOX')
    return conn


def list_latest_messages_imap(
    settings: Settings,
    limit: int = 2,
) -> dict[str, Any]:
    """List latest messages using IMAP."""
    conn = get_imap_connection(settings)
    
    try:
        # Search for all messages
        status, messages = conn.search(None, 'ALL')
        if status != 'OK':
            raise Exception(f"IMAP search failed: {status}")
        
        email_ids = messages[0].split()
        # Get the most recent messages
        recent_ids = email_ids[-limit:] if len(email_ids) > limit else email_ids
        
        messages_data = []
        for email_id in recent_ids:
            status, msg_data = conn.fetch(email_id, '(RFC822)')
            if status == 'OK':
                raw_email = msg_data[0][1]
                msg = email.message_from_bytes(raw_email)
                parsed = parse_email_message(msg)
                parsed['id'] = email_id.decode()  # Use IMAP UID as ID
                messages_data.append(parsed)
        
        # Sort by date descending
        messages_data.sort(key=lambda x: x['internal_date'], reverse=True)
        
        return {
            'mailbox_history_id': str(int(datetime.now(timezone.utc).timestamp() * 1000)),
            'page_token': None,
            'next_page_token': None,
            'count': len(messages_data),
            'messages': messages_data,
        }
    finally:
        conn.close()
        conn.logout()


def get_message_imap(settings: Settings, message_id: str) -> dict[str, Any]:
    """Get a specific message using IMAP."""
    conn = get_imap_connection(settings)
    
    try:
        status, msg_data = conn.fetch(message_id, '(RFC822)')
        if status != 'OK':
            raise Exception(f"IMAP fetch failed: {status}")
        
        raw_email = msg_data[0][1]
        msg = email.message_from_bytes(raw_email)
        parsed = parse_email_message(msg)
        parsed['id'] = message_id
        return parsed
    finally:
        conn.close()
        conn.logout()


def send_reply_imap(settings: Settings, original: dict[str, Any], reply_body: str) -> dict[str, Any]:
    """Send reply using SMTP."""
    if not settings.gmail_app_password:
        raise ValueError("GMAIL_APP_PASSWORD not set in environment")
    
    if not settings.support_inbox_email:
        raise ValueError("SUPPORT_INBOX_EMAIL not set in environment")
    
    # Remove spaces from app password
    app_password = settings.gmail_app_password.replace(' ', '')
    
    sender = settings.support_inbox_email
    subject = original.get('subject') or ''
    if not subject.lower().startswith('re:'):
        subject = f'Re: {subject}'
    
    msg = EmailMessage()
    msg['To'] = original['from']
    msg['From'] = sender
    msg['Subject'] = subject
    if original.get('message_id'):
        msg['In-Reply-To'] = original['message_id']
        msg['References'] = original['message_id']
    msg.set_content(reply_body)
    
    with smtplib.SMTP(settings.gmail_smtp_server, settings.gmail_smtp_port) as server:
        server.starttls()
        server.login(sender, app_password)
        server.send_message(msg)
    
    return {'id': f"sent-{int(datetime.now(timezone.utc).timestamp() * 1000)}"}


def add_label_imap(settings: Settings, message_id: str, label_name: str) -> None:
    """Add label to message using IMAP."""
    conn = get_imap_connection(settings)
    
    try:
        # IMAP uses flags/labels differently - we can use custom flags
        # For Gmail, we can use the X-GM-LABELS extension
        try:
            conn.store(message_id, '+X-GM-LABELS', label_name)
        except:
            # Fallback: just log that we couldn't add the label
            pass
    finally:
        conn.close()
        conn.logout()
