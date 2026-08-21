# Gmail Server

FastAPI service with:

- `GET /gmail/latest` for the latest Gmail messages through the Google Gmail API.
- `GET /gmail/history` for incremental Gmail changes after a stored history ID.
- `POST /openrouter/chat` for OpenRouter chat completions.
- `POST /knowledge/files` for indexing a knowledge file into Supabase pgvector.
- `POST /rag/query` for retrieval augmented generation over indexed files.
- `POST /agent/process-email` for the full BPO support-email workflow.
- `GET /agent/tickets` and `POST /agent/tickets/{ticket_id}/feedback` for review and learning.

## Setup

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Fill in `.env` with your Google OAuth client values, Gmail refresh token, and OpenRouter key.
Also set `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY`.

### Generate Google Refresh Token

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create OAuth 2.0 credentials for a Desktop Application
3. Download the client secrets JSON file as `client_secret.json`
4. **IMPORTANT**: Add redirect URI `http://localhost:8080/` to your OAuth credentials
5. Run the refresh token generator:

```powershell
python get_refresh_token.py
```

6. Complete the OAuth flow in your browser
7. Copy the refresh token to your `.env` file as `GOOGLE_REFRESH_TOKEN`

The script uses `access_type='offline'` and `prompt='consent'` to ensure Google provides a refresh token that can be used indefinitely.

The Google refresh token must include these scopes:

```text
https://www.googleapis.com/auth/gmail.readonly
https://www.googleapis.com/auth/gmail.send
https://www.googleapis.com/auth/gmail.modify
```

### Automatic Token Refresh

The application automatically:
- Loads tokens from `token.json` if available
- Refreshes expired access tokens using the refresh token
- Saves refreshed tokens back to `token.json` for persistence
- Falls back to the refresh token in `.env` if no token file exists

If you receive a 401 error indicating an invalid or expired refresh token:
1. Delete `token.json` if it exists
2. Regenerate the refresh token by running `python get_refresh_token.py`
3. Update the `GOOGLE_REFRESH_TOKEN` in your `.env` file
4. Restart the server

### Alternative: IMAP/SMTP with App Passwords (No OAuth)

If you prefer not to use OAuth refresh tokens, you can use IMAP/SMTP with Gmail App Passwords:

1. **Enable 2FA on your Google account** (required for App Passwords)
2. **Generate an App Password:**
   - Go to https://myaccount.google.com/apppasswords
   - Select "Mail" and your device
   - Copy the 16-character password
3. **Add to your `.env` file:**

```env
GMAIL_USE_IMAP=true
GMAIL_APP_PASSWORD=your-16-char-app-password
```

4. **Restart the server**

This method:
- Works with personal Gmail accounts
- No OAuth refresh token management needed
- Simpler setup
- App passwords don't expire

## Run

Before starting the API, run [supabase_schema.sql](supabase_schema.sql) in the Supabase SQL editor. It enables pgvector, creates the knowledge tables, and creates the `match_knowledge_chunks` RPC used by the API.

```powershell
uvicorn app.main:app --reload
```

Open:

```text
http://127.0.0.1:8000/docs
```

### Automatic Email Monitoring

When you start the server, it automatically monitors your Gmail inbox for new emails and processes them through the full agent workflow:

1. **Email Received** - New emails are detected from your support inbox
2. **Intent Classification** - Agent identifies customer intent (refund, complaint, query, etc.)
3. **Knowledge Base Search** - Searches your uploaded SOPs and FAQs for answers
4. **Confidence Scoring** - High confidence (>85%) → Auto reply, Low confidence → Escalate to human
5. **Auto Reply / Escalation** - Sends response or flags for human review
6. **Learning Loop** - Human corrections improve future responses

Configure monitoring in `.env`:
- `EMAIL_MONITORING_ENABLED=true` - Enable/disable automatic monitoring
- `EMAIL_POLL_INTERVAL_SECONDS=30` - How often to check for new emails (default: 30 seconds)

## Gmail endpoint

```http
GET /gmail/latest
GET /gmail/latest?limit=10
GET /gmail/latest?limit=10&page_token=NEXT_PAGE_TOKEN
```

The service asks Gmail for the newest message IDs, fetches each message by ID, then sorts by Gmail `internalDate` descending before returning them. The response includes `mailbox_history_id`; store it if you later add incremental sync, because Gmail history is the reliable way to continue without missing messages after the first page.

For strict no-miss continuation, store `mailbox_history_id` from `/gmail/latest`, then call:

```http
GET /gmail/history?start_history_id=123456
```

That endpoint walks all Gmail history pages and returns added messages in chronological sequence.

## OpenRouter endpoint

```http
POST /openrouter/chat
Content-Type: application/json

{
  "messages": [
    { "role": "user", "content": "Summarize my latest emails." }
  ],
  "model": "openai/gpt-4o-mini",
  "temperature": 0.2
}
```

## Knowledge file indexing

```http
POST /knowledge/files?chunk_sentences=8&overlap_sentences=1
Content-Type: multipart/form-data

file=@knowledge.txt
```

The file is decoded as text, split by periods into sentence chunks, embedded with:

```text
nvidia/llama-nemotron-embed-vl-1b-v2:free
```

Then each chunk is stored in Supabase `knowledge_chunks` as a pgvector embedding.

## RAG query

```http
POST /rag/query
Content-Type: application/json

{
  "question": "What does the knowledge file say about refunds?",
  "top_k": 5,
  "min_similarity": 0.0
}
```

The API embeds the question, retrieves the closest chunks from Supabase, and sends only those chunks as context to OpenRouter for the final answer.

## BPO email agent

Process one incoming support email by Gmail message ID:

```http
POST /agent/process-email
Content-Type: application/json

{
  "gmail_message_id": "GMAIL_MESSAGE_ID",
  "auto_reply": false,
  "top_k": 5
}
```

If `gmail_message_id` is omitted, the API processes the latest email from the configured Gmail inbox.

The response is also pushed into Supabase `support_tickets`:

```json
{
  "category": "Refund Request",
  "priority": "High",
  "sentiment": "Negative",
  "summary": "...",
  "draft_reply": "...",
  "confidence": 0.93,
  "requires_human": false,
  "ticket_id": "...",
  "action_taken": "drafted",
  "outbound_gmail_message_id": null
}
```

Behavior:

- Confidence `>= AGENT_CONFIDENCE_THRESHOLD` drafts a reply and marks the ticket resolved.
- Confidence below the threshold escalates the ticket, labels the Gmail message `Needs Human Review`, and stores a 2-line summary plus suggested reply.
- If `AGENT_AUTO_REPLY_ENABLED=true` or request `auto_reply=true`, high-confidence tickets are replied to through Gmail and labeled `AI Resolved`.
- If `CRM_WEBHOOK_URL` is set, the stored ticket is posted to that webhook.

List tickets:

```http
GET /agent/tickets?status=escalated
```

Record a human correction for the learning loop:

```http
POST /agent/tickets/{ticket_id}/feedback
Content-Type: application/json

{
  "corrected_category": "Refund Request",
  "corrected_priority": "High",
  "corrected_sentiment": "Negative",
  "corrected_reply": "Correct final answer sent by human.",
  "notes": "Use refund SOP section 3 next time."
}
```

Recent human corrections are included in future agent prompts so reply style and routing improve over time.
