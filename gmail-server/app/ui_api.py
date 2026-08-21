"""
UI Integration API - New endpoints for frontend integration
These endpoints complement the existing server without modifying it.
"""
import logging
from uuid import UUID
from typing import Any

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from httpx import HTTPStatusError, RequestError
from googleapiclient.errors import HttpError

from app.config import Settings, get_settings
from app.agent import record_human_feedback
from app.gmail import get_message, send_reply, add_label, InvalidRefreshTokenError
from app.supabase import eq_filter, supabase_get, supabase_patch
from app.rag import list_knowledge_files

logger = logging.getLogger(__name__)


class SendApprovedEmailRequest(BaseModel):
    """Request model for sending approved email from UI."""
    ticket_id: str = Field(..., description="ID of the ticket to send email for")
    approved_reply: str = Field(..., min_length=1, description="The approved email content to send")
    notes: str | None = Field(None, description="Optional notes from the human reviewer")
    corrected_category: str | None = Field(None, description="Optional corrected category")
    corrected_priority: str | None = Field(None, description="Optional corrected priority")
    corrected_sentiment: str | None = Field(None, description="Optional corrected sentiment")


async def send_approved_email(
    settings: Settings,
    ticket_id: str,
    approved_reply: str,
    notes: str | None = None,
    corrected_category: str | None = None,
    corrected_priority: str | None = None,
    corrected_sentiment: str | None = None,
) -> dict[str, Any]:
    """
    Send an approved email for a ticket.
    
    This function:
    1. Fetches the ticket from Supabase
    2. Retrieves the original Gmail message
    3. Sends the approved reply via Gmail
    4. Updates the ticket status and records human feedback
    5. Labels the Gmail message as "Human Resolved"
    
    Args:
        settings: Application settings
        ticket_id: ID of the ticket to process
        approved_reply: The approved email content to send
        notes: Optional notes from the reviewer
        corrected_category: Optional corrected category
        corrected_priority: Optional corrected priority
        corrected_sentiment: Optional corrected sentiment
    
    Returns:
        Dictionary with success status and details
    """
    # Fetch the ticket from Supabase
    rows = await supabase_get(
        settings,
        "support_tickets",
        f"select=*&id={eq_filter(ticket_id)}&limit=1"
    )
    
    if not rows:
        raise ValueError(f"Ticket with ID {ticket_id} not found")
    
    ticket = rows[0]
    gmail_message_id = ticket.get("gmail_message_id")
    
    if not gmail_message_id:
        raise ValueError("Ticket has no associated Gmail message ID")
    
    # Get the original Gmail message
    try:
        email = get_message(settings, gmail_message_id)
    except HttpError as exc:
        logger.error(f"Failed to retrieve Gmail message {gmail_message_id}: {exc}")
        raise ValueError(f"Failed to retrieve Gmail message: {exc}")
    except InvalidRefreshTokenError as exc:
        logger.error(f"Invalid Gmail credentials: {exc}")
        raise ValueError(f"Gmail authentication failed: {exc}")
    
    # Send the approved reply
    try:
        sent = send_reply(settings, email, approved_reply)
        outbound_message_id = sent.get("id")
        logger.info(f"Successfully sent reply for ticket {ticket_id}, Gmail message ID: {outbound_message_id}")
    except HttpError as exc:
        logger.error(f"Failed to send Gmail reply for ticket {ticket_id}: {exc}")
        raise ValueError(f"Failed to send email: {exc}")
    except InvalidRefreshTokenError as exc:
        logger.error(f"Invalid Gmail credentials when sending reply: {exc}")
        raise ValueError(f"Gmail authentication failed: {exc}")
    
    # Label the message as "Human Resolved"
    try:
        add_label(settings, gmail_message_id, "Human Resolved")
        logger.info(f"Added 'Human Resolved' label to message {gmail_message_id}")
    except Exception as exc:
        logger.warning(f"Failed to add label to message {gmail_message_id}: {exc}")
        # Don't fail the whole operation if labeling fails
    
    # Record human feedback for learning
    try:
        from app.agent import FeedbackRequest
        feedback = FeedbackRequest(
            corrected_reply=approved_reply,
            notes=notes or "Approved and sent via UI",
            corrected_category=corrected_category,
            corrected_priority=corrected_priority,
            corrected_sentiment=corrected_sentiment,
        )
        await record_human_feedback(
            settings=settings,
            ticket_id=UUID(ticket_id),
            feedback=feedback
        )
        logger.info(f"Recorded human feedback for ticket {ticket_id}")
    except Exception as exc:
        logger.warning(f"Failed to record human feedback for ticket {ticket_id}: {exc}")
        # Don't fail the whole operation if feedback recording fails
    
    # Update ticket status
    try:
        patch_data = {
            "status": "resolved",
            "draft_reply": approved_reply,
            "action_taken": "human_approved",
            "outbound_gmail_message_id": outbound_message_id,
        }
        
        if corrected_category:
            patch_data["category"] = corrected_category
        if corrected_priority:
            patch_data["priority"] = corrected_priority
        if corrected_sentiment:
            patch_data["sentiment"] = corrected_sentiment
        
        await supabase_patch(
            settings,
            "support_tickets",
            f"id={eq_filter(ticket_id)}",
            patch_data
        )
        logger.info(f"Updated ticket {ticket_id} status to resolved")
    except Exception as exc:
        logger.error(f"Failed to update ticket {ticket_id}: {exc}")
        # Don't fail the operation if update fails, but log it
    
    return {
        "success": True,
        "ticket_id": ticket_id,
        "outbound_message_id": outbound_message_id,
        "message": "Email sent successfully and ticket resolved"
    }


class GetTicketDetailRequest(BaseModel):
    """Request model for getting detailed ticket information."""
    ticket_id: str = Field(..., description="ID of the ticket to retrieve")


async def get_ticket_detail(settings: Settings, ticket_id: str) -> dict[str, Any]:
    """
    Get detailed information about a specific ticket including the original email.
    
    Args:
        settings: Application settings
        ticket_id: ID of the ticket to retrieve
    
    Returns:
        Dictionary with ticket details and original email content
    """
    # Fetch the ticket from Supabase
    rows = await supabase_get(
        settings,
        "support_tickets",
        f"select=*&id={eq_filter(ticket_id)}&limit=1"
    )
    
    if not rows:
        raise ValueError(f"Ticket with ID {ticket_id} not found")
    
    ticket = rows[0]
    
    # Get the original Gmail message if available
    gmail_message_id = ticket.get("gmail_message_id")
    if gmail_message_id:
        try:
            email = get_message(settings, gmail_message_id)
            ticket["original_email"] = email
        except Exception as exc:
            logger.warning(f"Failed to retrieve original email for ticket {ticket_id}: {exc}")
            ticket["original_email"] = None
    
    return ticket


class UpdateTicketStatusRequest(BaseModel):
    """Request model for updating ticket status without sending email."""
    ticket_id: str = Field(..., description="ID of the ticket to update")
    status: str = Field(..., description="New status (e.g., 'in_progress', 'pending', 'resolved')")
    notes: str | None = Field(None, description="Optional notes about the status change")


async def update_ticket_status(
    settings: Settings,
    ticket_id: str,
    status: str,
    notes: str | None = None,
) -> dict[str, Any]:
    """
    Update ticket status without sending an email.
    Useful for marking tickets as in progress or pending further review.
    
    Args:
        settings: Application settings
        ticket_id: ID of the ticket to update
        status: New status
        notes: Optional notes
    
    Returns:
        Dictionary with updated ticket information
    """
    # Verify ticket exists
    rows = await supabase_get(
        settings,
        "support_tickets",
        f"select=*&id={eq_filter(ticket_id)}&limit=1"
    )
    
    if not rows:
        raise ValueError(f"Ticket with ID {ticket_id} not found")
    
    # Update ticket status
    patch_data = {"status": status}
    if notes:
        patch_data["notes"] = notes
    
    updated = await supabase_patch(
        settings,
        "support_tickets",
        f"id={eq_filter(ticket_id)}",
        patch_data
    )
    
    logger.info(f"Updated ticket {ticket_id} status to {status}")
    
    return updated[0] if updated else {"success": True, "message": "Status updated"}


async def get_knowledge_files_ui(settings: Settings) -> dict[str, Any]:
    """
    Get knowledge files in a UI-friendly format.
    
    This endpoint provides a simplified list of knowledge files
    with the information needed for the UI knowledge base management.
    
    Args:
        settings: Application settings
    
    Returns:
        Dictionary with files list and metadata
    """
    files = await list_knowledge_files(settings)
    
    # Transform to UI-friendly format
    ui_files = []
    for file in files:
        ui_files.append({
            "id": file.get("id"),
            "file_name": file.get("file_name"),
            "chunk_count": file.get("metadata", {}).get("chunk_count", 0),
            "created_at": file.get("created_at"),
        })
    
    return {
        "files": ui_files,
        "total_count": len(ui_files)
    }
