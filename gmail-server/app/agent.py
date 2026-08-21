import json
import re
from typing import Any, Literal
from uuid import UUID

import httpx
from pydantic import BaseModel, Field

from app.config import Settings
from app.gmail import add_label, get_message, list_latest_messages, send_reply
from app.openrouter import ChatMessage, OpenRouterRequest, create_chat_completion
from app.rag import match_chunks
from app.supabase import eq_filter, supabase_get, supabase_insert, supabase_patch


INTENT_CATEGORIES = [
    "Order Status Query",
    "Refund Request",
    "Complaint",
    "Account Issue",
    "General Question",
]

VALID_PRIORITIES = {"Low", "Medium", "High", "Urgent"}
VALID_SENTIMENTS = {"Positive", "Neutral", "Negative"}


class ProcessEmailRequest(BaseModel):
    gmail_message_id: str | None = None
    auto_reply: bool | None = None
    top_k: int = Field(default=5, ge=1, le=20)


class AgentDecision(BaseModel):
    category: str
    priority: Literal["Low", "Medium", "High", "Urgent"]
    sentiment: Literal["Positive", "Neutral", "Negative"]
    summary: str
    draft_reply: str
    confidence: float = Field(ge=0, le=1)
    requires_human: bool


class FeedbackRequest(BaseModel):
    corrected_category: str | None = None
    corrected_priority: Literal["Low", "Medium", "High", "Urgent"] | None = None
    corrected_sentiment: Literal["Positive", "Neutral", "Negative"] | None = None
    corrected_reply: str = Field(min_length=1)
    notes: str | None = None


def extract_json_object(text: str) -> dict[str, Any]:
    match = re.search(r"\{.*\}", text, flags=re.DOTALL)
    if not match:
        raise ValueError("Model did not return a JSON object.")
    return json.loads(match.group(0))


def validate_incoming_email(email: dict[str, Any]) -> None:
    body = (email.get("body") or email.get("snippet") or "").strip()
    if not body:
        raise ValueError("Incoming email has no readable body or snippet.")


def email_to_text(email: dict[str, Any]) -> str:
    body = email.get("body") or email.get("snippet") or ""
    return (
        f"From: {email.get('from')}\n"
        f"Subject: {email.get('subject')}\n"
        f"Date: {email.get('date')}\n\n"
        f"{body}"
    ).strip()


async def recent_learning_examples(settings: Settings, limit: int = 5) -> list[dict[str, Any]]:
    query = (
        "select=corrected_category,corrected_priority,corrected_sentiment,"
        "corrected_reply,notes,created_at&order=created_at.desc"
        f"&limit={limit}"
    )
    return await supabase_get(settings, "agent_corrections", query)


def build_agent_prompt(
    email: dict[str, Any],
    knowledge_matches: list[dict[str, Any]],
    learning_examples: list[dict[str, Any]],
    confidence_threshold: float,
) -> list[ChatMessage]:
    knowledge_context = "\n\n".join(
        f"Source {index + 1} ({match['file_name']} chunk {match['chunk_index']}, "
        f"similarity {match['similarity']:.3f}):\n{match['content']}"
        for index, match in enumerate(knowledge_matches)
    ) or "No matching knowledge base context found."

    learning_context = "\n\n".join(
        (
            f"Correction {index + 1}: category={item.get('corrected_category')}, "
            f"priority={item.get('corrected_priority')}, sentiment={item.get('corrected_sentiment')}\n"
            f"Corrected reply: {item.get('corrected_reply')}\n"
            f"Notes: {item.get('notes') or ''}"
        )
        for index, item in enumerate(learning_examples)
    ) or "No human corrections yet."

    schema = {
        "category": "Refund Request",
        "priority": "High",
        "sentiment": "Negative",
        "summary": "Two-line customer issue summary.",
        "draft_reply": "Professional support reply.",
        "confidence": 0.93,
        "requires_human": False,
    }

    return [
        ChatMessage(
            role="system",
            content=(
                "You are a BPO support email agent. Classify the incoming email, use only the "
                "knowledge base context for policy/product facts, draft a concise professional reply, "
                "and decide if a human is required. Return only valid JSON matching the requested schema. "
                f"Valid categories: {', '.join(INTENT_CATEGORIES)}. "
                f"Valid priority values: {', '.join(sorted(VALID_PRIORITIES))}. "
                f"Valid sentiment values: {', '.join(sorted(VALID_SENTIMENTS))}. "
                f"Set requires_human=true when confidence is below {confidence_threshold:.2f}, "
                "the knowledge context is insufficient, refund/account action needs approval, or the customer is angry. "
                "Negative case rules: if the email body is empty or unclear, set requires_human=true and confidence<=0.3; "
                "if no knowledge context is available, do not invent policy facts and set requires_human=true; "
                "if the customer mentions legal action or fraud, set priority=Urgent and requires_human=true; "
                "never promise refunds, credits, or account changes unless supported by the knowledge context; "
                "summary must be at most two lines; draft_reply must be a complete professional email body; "
                "return raw JSON only with no markdown fences or extra commentary."
            ),
        ),
        ChatMessage(
            role="user",
            content=(
                f"Incoming email:\n{email_to_text(email)}\n\n"
                f"Knowledge base context:\n{knowledge_context}\n\n"
                f"Recent human corrections for learning:\n{learning_context}\n\n"
                f"Return this JSON shape only:\n{json.dumps(schema)}"
            ),
        ),
    ]


def normalize_decision(payload: dict[str, Any], threshold: float, max_similarity: float) -> AgentDecision:
    confidence = float(payload.get("confidence", 0))
    if max_similarity <= 0:
        confidence = min(confidence, 0.5)
    elif max_similarity < 0.50:
        confidence = min(confidence, 0.75)

    category = str(payload.get("category") or "General Question")
    if category not in INTENT_CATEGORIES:
        category = "General Question"

    priority = str(payload.get("priority") or "Medium")
    if priority not in VALID_PRIORITIES:
        priority = "Medium"

    sentiment = str(payload.get("sentiment") or "Neutral")
    if sentiment not in VALID_SENTIMENTS:
        sentiment = "Neutral"

    summary = str(payload.get("summary") or "").strip()
    draft_reply = str(payload.get("draft_reply") or "").strip()
    requires_human = bool(payload.get("requires_human", False)) or confidence < threshold

    if not summary:
        summary = "Customer issue requires manual review."
        requires_human = True
    if not draft_reply:
        draft_reply = "Thank you for reaching out. Our support team will review your message and respond shortly."
        requires_human = True

    return AgentDecision(
        category=category,
        priority=priority,
        sentiment=sentiment,
        summary=summary,
        draft_reply=draft_reply,
        confidence=round(max(0.0, min(1.0, confidence)), 4),
        requires_human=requires_human,
    )


def escalation_fallback_decision(email: dict[str, Any], reason: str) -> AgentDecision:
    subject = email.get("subject") or "(no subject)"
    sender = email.get("from") or "unknown sender"
    return AgentDecision(
        category="General Question",
        priority="Medium",
        sentiment="Neutral",
        summary=(
            f"Automatic escalation for email from {sender} about '{subject}'. "
            f"Reason: {reason}"
        ),
        draft_reply=(
            "Thank you for contacting us. We have received your message and a support "
            "specialist will review it and respond shortly."
        ),
        confidence=0.0,
        requires_human=True,
    )


def parse_completion_content(completion: dict[str, Any]) -> str:
    content = completion.get("choices", [{}])[0].get("message", {}).get("content", "")
    if not str(content).strip():
        raise ValueError("Model returned empty content.")
    return str(content)


async def classify_and_draft(
    settings: Settings,
    email: dict[str, Any],
    top_k: int,
) -> tuple[AgentDecision, list[dict[str, Any]], dict[str, Any]]:
    query = email_to_text(email)
    
    # Try to get knowledge base matches, but continue if embeddings fail (rate limiting)
    matches: list[dict[str, Any]] = []
    try:
        matches = await match_chunks(settings, query, top_k=top_k, min_similarity=0.0)
    except Exception as e:
        # Log but continue - will escalate to human due to low confidence
        print(f"Warning: Knowledge base search failed (likely rate limited): {e}")
    
    learning_examples = await recent_learning_examples(settings)
    max_similarity = max((float(match.get("similarity") or 0) for match in matches), default=0.0)
    
    # If no relevant knowledge base matches (similarity too low), escalate immediately
    # without calling the LLM - only reply based on knowledge base
    if max_similarity < 0.35:
        reason = f"No relevant knowledge base found (max similarity: {max_similarity:.3f}). Escalating to human."
        return escalation_fallback_decision(email, reason), matches, {"error": reason}
    
    messages = build_agent_prompt(
        email=email,
        knowledge_matches=matches,
        learning_examples=learning_examples,
        confidence_threshold=settings.agent_confidence_threshold,
    )

    last_error: Exception | None = None
    completion: dict[str, Any] = {}
    for attempt in range(settings.agent_llm_parse_retries):
        try:
            completion = await create_chat_completion(
                settings=settings,
                request=OpenRouterRequest(messages=messages, temperature=0.1),
            )
            content = parse_completion_content(completion)
            raw_decision = extract_json_object(content)
            return (
                normalize_decision(raw_decision, settings.agent_confidence_threshold, max_similarity),
                matches,
                completion,
            )
        except (ValueError, json.JSONDecodeError, TypeError, KeyError) as exc:
            last_error = exc
            if attempt + 1 < settings.agent_llm_parse_retries:
                messages = messages + [
                    ChatMessage(
                        role="user",
                        content=(
                            "Your previous response was invalid or incomplete. "
                            "Return only one valid JSON object matching the requested schema."
                        ),
                    )
                ]

    reason = str(last_error or "LLM response could not be parsed.")
    return escalation_fallback_decision(email, reason), matches, completion or {"error": reason}


async def upsert_support_ticket(
    settings: Settings,
    email: dict[str, Any],
    decision: AgentDecision,
    matches: list[dict[str, Any]],
    action_taken: str,
    outbound_message_id: str | None,
) -> dict[str, Any]:
    payload = {
        "gmail_message_id": email["id"],
        "gmail_thread_id": email.get("thread_id"),
        "customer_email": email.get("from"),
        "subject": email.get("subject"),
        "email_body": email.get("body") or email.get("snippet"),
        "category": decision.category,
        "priority": decision.priority,
        "sentiment": decision.sentiment,
        "summary": decision.summary,
        "draft_reply": decision.draft_reply,
        "confidence": decision.confidence,
        "requires_human": decision.requires_human,
        "status": {
            "auto_replied": "resolved",
            "escalated": "escalated",
            "drafted": "drafted",
        }.get(action_taken, "new"),
        "action_taken": action_taken,
        "outbound_gmail_message_id": outbound_message_id,
        "matched_chunks": matches,
    }

    existing = await supabase_get(
        settings,
        "support_tickets",
        f"select=id&gmail_message_id={eq_filter(email['id'])}&limit=1",
    )
    if existing:
        return (
            await supabase_patch(
                settings,
                "support_tickets",
                f"id={eq_filter(existing[0]['id'])}",
                payload,
            )
        )[0]
    return (await supabase_insert(settings, "support_tickets", payload))[0]


async def log_interaction(
    settings: Settings,
    ticket_id: str,
    event_type: str,
    payload: dict[str, Any],
) -> None:
    await supabase_insert(
        settings,
        "agent_interactions",
        {"ticket_id": ticket_id, "event_type": event_type, "payload": payload},
        return_rows=False,
    )


async def notify_crm(settings: Settings, ticket: dict[str, Any]) -> bool:
    if not settings.crm_webhook_url:
        return True
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(settings.crm_webhook_url, json=ticket)
            response.raise_for_status()
        return True
    except httpx.HTTPError:
        return False


async def process_support_email(settings: Settings, request: ProcessEmailRequest) -> dict[str, Any]:
    if request.gmail_message_id:
        email = get_message(settings, request.gmail_message_id)
    else:
        latest = list_latest_messages(settings, limit=1)
        if not latest["messages"]:
            raise ValueError("No email found in support inbox.")
        email = latest["messages"][0]

    validate_incoming_email(email)

    decision, matches, completion = await classify_and_draft(settings, email, request.top_k)

    should_auto_reply = (
        (settings.agent_auto_reply_enabled if request.auto_reply is None else request.auto_reply)
        and not decision.requires_human
        and bool(decision.draft_reply.strip())
    )
    outbound_message_id: str | None = None
    if should_auto_reply:
        sent = send_reply(settings, email, decision.draft_reply)
        outbound_message_id = sent.get("id")
        action_taken = "auto_replied"
        add_label(settings, email["id"], "AI Resolved")
    else:
        action_taken = "escalated" if decision.requires_human else "drafted"
        add_label(settings, email["id"], "Needs Human Review" if decision.requires_human else "AI Drafted")

    ticket = await upsert_support_ticket(
        settings=settings,
        email=email,
        decision=decision,
        matches=matches,
        action_taken=action_taken,
        outbound_message_id=outbound_message_id,
    )
    await log_interaction(
        settings,
        ticket["id"],
        action_taken,
        {
            "decision": decision.model_dump(),
            "email": email,
            "openrouter_completion": completion,
        },
    )
    if not await notify_crm(settings, ticket):
        await log_interaction(
            settings,
            ticket["id"],
            "crm_notify_failed",
            {"ticket_id": ticket["id"]},
        )

    result = decision.model_dump()
    result["ticket_id"] = ticket["id"]
    result["action_taken"] = action_taken
    result["outbound_gmail_message_id"] = outbound_message_id
    return result


async def list_support_tickets(settings: Settings, limit: int, status: str | None) -> list[dict[str, Any]]:
    query = (
        "select=id,gmail_message_id,customer_email,subject,category,priority,sentiment,"
        "summary,draft_reply,confidence,requires_human,status,action_taken,created_at,updated_at"
        f"&order=created_at.desc&limit={limit}"
    )
    if status:
        query += f"&status={eq_filter(status)}"
    return await supabase_get(settings, "support_tickets", query)


async def record_human_feedback(
    settings: Settings,
    ticket_id: UUID,
    feedback: FeedbackRequest,
) -> dict[str, Any]:
    rows = await supabase_get(settings, "support_tickets", f"select=*&id={eq_filter(str(ticket_id))}&limit=1")
    if not rows:
        raise ValueError("Ticket not found.")
    ticket = rows[0]

    correction = (
        await supabase_insert(
            settings,
            "agent_corrections",
            {
                "ticket_id": str(ticket_id),
                "original_category": ticket.get("category"),
                "original_priority": ticket.get("priority"),
                "original_sentiment": ticket.get("sentiment"),
                "original_reply": ticket.get("draft_reply"),
                "corrected_category": feedback.corrected_category,
                "corrected_priority": feedback.corrected_priority,
                "corrected_sentiment": feedback.corrected_sentiment,
                "corrected_reply": feedback.corrected_reply,
                "notes": feedback.notes,
            },
        )
    )[0]

    patch = {
        "status": "resolved",
        "draft_reply": feedback.corrected_reply,
        "category": feedback.corrected_category or ticket.get("category"),
        "priority": feedback.corrected_priority or ticket.get("priority"),
        "sentiment": feedback.corrected_sentiment or ticket.get("sentiment"),
    }
    await supabase_patch(settings, "support_tickets", f"id={eq_filter(str(ticket_id))}", patch)
    await log_interaction(settings, str(ticket_id), "human_correction", correction)
    return correction
