import asyncio
import logging
from contextlib import asynccontextmanager
from uuid import UUID

from fastapi import Depends, FastAPI, File, HTTPException, Query, UploadFile
from googleapiclient.errors import HttpError
from httpx import HTTPStatusError, RequestError

from app.config import Settings, get_settings
from app.agent import (
    FeedbackRequest,
    ProcessEmailRequest,
    list_support_tickets,
    process_support_email,
    record_human_feedback,
)
from app.email_monitor import get_email_monitor
from app.gmail import InvalidRefreshTokenError, list_latest_messages, list_message_history
from app.openrouter import OpenRouterRequest, create_chat_completion
from app.rag import RagQueryRequest, answer_rag_query, index_knowledge_file, list_knowledge_files
from app.ui_api import (
    SendApprovedEmailRequest,
    GetTicketDetailRequest,
    UpdateTicketStatusRequest,
    send_approved_email,
    get_ticket_detail,
    update_ticket_status,
    get_knowledge_files_ui,
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage application lifespan - start/stop email monitoring."""
    settings = get_settings()
    monitor = get_email_monitor(settings)
    
    # Start email monitoring in background
    if settings.email_monitoring_enabled:
        logger.info("Starting email monitoring background task...")
        asyncio.create_task(monitor.start())
    
    yield
    
    # Stop email monitoring
    if settings.email_monitoring_enabled:
        logger.info("Stopping email monitoring...")
        await monitor.stop()


app = FastAPI(title="Gmail Server", version="1.0.0", lifespan=lifespan)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/gmail/latest")
def latest_gmail(
    limit: int = Query(default=2, ge=1, le=2),
    page_token: str | None = Query(default=None, min_length=1),
    settings: Settings = Depends(get_settings),
):
    try:
        return list_latest_messages(settings=settings, limit=limit, page_token=page_token)
    except InvalidRefreshTokenError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except HttpError as exc:
        status = exc.resp.status if exc.resp else 502
        raise HTTPException(status_code=status, detail=str(exc)) from exc


@app.get("/gmail/history")
def gmail_history(
    start_history_id: str = Query(..., min_length=1),
    settings: Settings = Depends(get_settings),
):
    try:
        return list_message_history(settings=settings, start_history_id=start_history_id)
    except InvalidRefreshTokenError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except HttpError as exc:
        status = exc.resp.status if exc.resp else 502
        raise HTTPException(status_code=status, detail=str(exc)) from exc


@app.post("/openrouter/chat")
async def openrouter_chat(
    request: OpenRouterRequest,
    settings: Settings = Depends(get_settings),
):
    try:
        return await create_chat_completion(settings=settings, request=request)
    except HTTPStatusError as exc:
        raise HTTPException(
            status_code=exc.response.status_code,
            detail=exc.response.text,
        ) from exc
    except RequestError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/knowledge/files")
async def upload_knowledge_file(
    file: UploadFile = File(...),
    chunk_sentences: int = Query(default=8, ge=1, le=50),
    overlap_sentences: int = Query(default=1, ge=0, le=10),
    settings: Settings = Depends(get_settings),
):
    if overlap_sentences >= chunk_sentences:
        raise HTTPException(
            status_code=422,
            detail="overlap_sentences must be smaller than chunk_sentences.",
        )

    content = await file.read()
    if not content:
        raise HTTPException(status_code=422, detail="Uploaded knowledge file is empty.")

    try:
        return await index_knowledge_file(
            settings=settings,
            file_name=file.filename or "knowledge.txt",
            content=content,
            chunk_sentences=chunk_sentences,
            overlap_sentences=overlap_sentences,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except HTTPStatusError as exc:
        raise HTTPException(
            status_code=exc.response.status_code,
            detail=exc.response.text,
        ) from exc
    except RequestError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get("/knowledge/files")
async def get_knowledge_files(settings: Settings = Depends(get_settings)):
    try:
        return await list_knowledge_files(settings)
    except HTTPStatusError as exc:
        raise HTTPException(
            status_code=exc.response.status_code,
            detail=exc.response.text,
        ) from exc
    except RequestError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/rag/query")
async def rag_query(
    request: RagQueryRequest,
    settings: Settings = Depends(get_settings),
):
    try:
        return await answer_rag_query(settings=settings, request=request)
    except HTTPStatusError as exc:
        raise HTTPException(
            status_code=exc.response.status_code,
            detail=exc.response.text,
        ) from exc
    except RequestError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/agent/process-email")
async def agent_process_email(
    request: ProcessEmailRequest,
    settings: Settings = Depends(get_settings),
):
    try:
        return await process_support_email(settings=settings, request=request)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except HTTPStatusError as exc:
        raise HTTPException(
            status_code=exc.response.status_code,
            detail=exc.response.text,
        ) from exc
    except (RequestError, HttpError, InvalidRefreshTokenError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get("/agent/tickets")
async def agent_tickets(
    limit: int = Query(default=50, ge=1, le=200),
    status: str | None = Query(default=None),
    settings: Settings = Depends(get_settings),
):
    try:
        return await list_support_tickets(settings=settings, limit=limit, status=status)
    except HTTPStatusError as exc:
        raise HTTPException(
            status_code=exc.response.status_code,
            detail=exc.response.text,
        ) from exc
    except RequestError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/agent/tickets/{ticket_id}/feedback")
async def agent_ticket_feedback(
    ticket_id: UUID,
    request: FeedbackRequest,
    settings: Settings = Depends(get_settings),
):
    try:
        return await record_human_feedback(settings=settings, ticket_id=ticket_id, feedback=request)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except HTTPStatusError as exc:
        raise HTTPException(
            status_code=exc.response.status_code,
            detail=exc.response.text,
        ) from exc
    except RequestError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


# ============ UI Integration Endpoints ============
# These endpoints are specifically designed for frontend integration

@app.post("/ui/send-approved-email")
async def ui_send_approved_email(
    request: SendApprovedEmailRequest,
    settings: Settings = Depends(get_settings),
):
    """
    Send an approved email for a ticket from the UI.
    
    This endpoint:
    - Sends the approved reply via Gmail
    - Updates the ticket status to resolved
    - Records human feedback for learning
    - Labels the Gmail message as "Human Resolved"
    
    This is the primary endpoint for the UI's "Approve & Send" functionality.
    """
    try:
        result = await send_approved_email(
            settings=settings,
            ticket_id=request.ticket_id,
            approved_reply=request.approved_reply,
            notes=request.notes,
            corrected_category=request.corrected_category,
            corrected_priority=request.corrected_priority,
            corrected_sentiment=request.corrected_sentiment,
        )
        return result
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except HttpError as exc:
        status = exc.resp.status if exc.resp else 502
        raise HTTPException(status_code=status, detail=str(exc)) from exc
    except InvalidRefreshTokenError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except HTTPStatusError as exc:
        raise HTTPException(
            status_code=exc.response.status_code,
            detail=exc.response.text,
        ) from exc
    except RequestError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get("/ui/tickets/{ticket_id}")
async def ui_get_ticket_detail(
    ticket_id: str,
    settings: Settings = Depends(get_settings),
):
    """
    Get detailed information about a specific ticket including the original email.
    
    This endpoint provides the full ticket details needed for the review interface,
    including the original Gmail message content.
    """
    try:
        return await get_ticket_detail(settings=settings, ticket_id=ticket_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except HTTPStatusError as exc:
        raise HTTPException(
            status_code=exc.response.status_code,
            detail=exc.response.text,
        ) from exc
    except RequestError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.patch("/ui/tickets/{ticket_id}/status")
async def ui_update_ticket_status(
    ticket_id: str,
    request: UpdateTicketStatusRequest,
    settings: Settings = Depends(get_settings),
):
    """
    Update ticket status without sending an email.
    
    This endpoint is useful for:
    - Marking tickets as "in_progress" when a human starts reviewing
    - Marking tickets as "pending" for later review
    - Other status changes that don't require sending an email
    """
    try:
        return await update_ticket_status(
            settings=settings,
            ticket_id=ticket_id,
            status=request.status,
            notes=request.notes,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except HTTPStatusError as exc:
        raise HTTPException(
            status_code=exc.response.status_code,
            detail=exc.response.text,
        ) from exc
    except RequestError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get("/ui/knowledge/files")
async def ui_get_knowledge_files(
    settings: Settings = Depends(get_settings),
):
    """
    Get knowledge files in a UI-friendly format.
    
    This endpoint provides a simplified list of knowledge files
    with the information needed for the UI knowledge base management screen.
    
    The UI uses this to display uploaded files and their metadata.
    """
    try:
        return await get_knowledge_files_ui(settings)
    except HTTPStatusError as exc:
        raise HTTPException(
            status_code=exc.response.status_code,
            detail=exc.response.text,
        ) from exc
    except RequestError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
