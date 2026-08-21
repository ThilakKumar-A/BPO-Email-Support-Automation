# UI Integration API Documentation

This document describes the new API endpoints created specifically for frontend integration. These endpoints complement the existing server without modifying any existing functionality.

## Overview

The UI Integration API provides four new endpoints designed specifically for the React frontend:

1. **POST /ui/send-approved-email** - Send approved emails from the UI
2. **GET /ui/tickets/{ticket_id}** - Get detailed ticket information
3. **PATCH /ui/tickets/{ticket_id}/status** - Update ticket status
4. **GET /ui/knowledge/files** - Get knowledge files for the UI

## Endpoints

### 1. Send Approved Email

**Endpoint:** `POST /ui/send-approved-email`

**Description:** Sends an approved email for a ticket from the UI. This is the primary endpoint for the "Approve & Send" functionality.

**Request Body:**
```json
{
  "ticket_id": "string (required)",
  "approved_reply": "string (required, min_length=1)",
  "notes": "string (optional)",
  "corrected_category": "string (optional)",
  "corrected_priority": "string (optional)",
  "corrected_sentiment": "string (optional)"
}
```

**Response:**
```json
{
  "success": true,
  "ticket_id": "string",
  "outbound_message_id": "string",
  "message": "Email sent successfully and ticket resolved"
}
```

**What it does:**
- Retrieves the original Gmail message
- Sends the approved reply via Gmail
- Updates the ticket status to "resolved"
- Records human feedback for AI learning
- Labels the Gmail message as "Human Resolved"

**Error Responses:**
- `404` - Ticket not found
- `401` - Invalid Gmail credentials
- `502` - Gmail API error or network error

---

### 2. Get Ticket Detail

**Endpoint:** `GET /ui/tickets/{ticket_id}`

**Description:** Gets detailed information about a specific ticket including the original email content.

**Path Parameters:**
- `ticket_id` (string, required): The ID of the ticket to retrieve

**Response:**
```json
{
  "id": "string",
  "gmail_message_id": "string",
  "customer_email": "string",
  "subject": "string",
  "category": "string",
  "priority": "string",
  "sentiment": "string",
  "summary": "string",
  "draft_reply": "string",
  "confidence": number,
  "requires_human": boolean,
  "status": "string",
  "action_taken": "string",
  "created_at": "string",
  "updated_at": "string",
  "original_email": {
    "id": "string",
    "from": "string",
    "subject": "string",
    "body": "string",
    "snippet": "string",
    "date": "string"
  }
}
```

**What it does:**
- Fetches ticket details from Supabase
- Retrieves the original Gmail message content
- Returns complete ticket information for the review interface

**Error Responses:**
- `404` - Ticket not found
- `502` - Network or database error

---

### 3. Update Ticket Status

**Endpoint:** `PATCH /ui/tickets/{ticket_id}/status`

**Description:** Updates ticket status without sending an email. Useful for marking tickets as in progress or pending.

**Path Parameters:**
- `ticket_id` (string, required): The ID of the ticket to update

**Request Body:**
```json
{
  "status": "string (required)",
  "notes": "string (optional)"
}
```

**Response:**
```json
{
  "id": "string",
  "status": "string",
  "notes": "string",
  "updated_at": "string"
}
```

**What it does:**
- Updates the ticket status in Supabase
- Adds optional notes about the status change
- Does NOT send any email

**Use Cases:**
- Marking tickets as "in_progress" when a human starts reviewing
- Marking tickets as "pending" for later review
- Other status changes that don't require email sending

**Error Responses:**
- `404` - Ticket not found
- `502` - Network or database error

---

### 4. Get Knowledge Files

**Endpoint:** `GET /ui/knowledge/files`

**Description:** Gets knowledge files in a UI-friendly format for the knowledge base management screen.

**Response:**
```json
{
  "files": [
    {
      "id": "string",
      "file_name": "string",
      "chunk_count": number,
      "created_at": "string"
    }
  ],
  "total_count": number
}
```

**What it does:**
- Fetches all knowledge files from Supabase
- Transforms data to UI-friendly format
- Includes chunk count and creation date
- Provides total count for UI display

**Use Cases:**
- Displaying uploaded files in the knowledge base screen
- Showing file metadata (name, chunks, upload date)
- Managing knowledge base content

**Error Responses:**
- `502` - Network or database error

---

## Integration with Existing Endpoints

The new UI endpoints work alongside the existing endpoints:

### Existing Endpoints (unchanged):
- `GET /agent/tickets` - List all tickets (still used by UI)
- `POST /agent/tickets/{ticket_id}/feedback` - Record human feedback (still available)
- `POST /agent/process-email` - Process incoming emails (unchanged)

### New UI Endpoints:
- `POST /ui/send-approved-email` - New: Send approved emails
- `GET /ui/tickets/{ticket_id}` - New: Get ticket details with original email
- `PATCH /ui/tickets/{ticket_id}/status` - New: Update status without email
- `GET /ui/knowledge/files` - New: Get knowledge files for UI

## Usage Example

### Frontend Integration (React)

```typescript
// Approve and send email
const handleApprove = async (ticketId: string, approvedReply: string, comment?: string) => {
  const response = await fetch('/api/ui/send-approved-email', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      ticket_id: ticketId,
      approved_reply: approvedReply,
      notes: comment || 'Approved by human',
    }),
  });
  
  if (response.ok) {
    const result = await response.json();
    console.log('Email sent:', result);
  }
};

// Update ticket status (for request changes)
const handleRequestChanges = async (ticketId: string, comment?: string) => {
  const response = await fetch(`/api/ui/tickets/${ticketId}/status`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      status: 'pending_changes',
      notes: comment || 'Changes requested by human',
    }),
  });
  
  if (response.ok) {
    console.log('Status updated');
  }
};

// Get ticket details
const getTicketDetail = async (ticketId: string) => {
  const response = await fetch(`/api/ui/tickets/${ticketId}`);
  if (response.ok) {
    const ticket = await response.json();
    return ticket;
  }
};

// Get knowledge files
const getKnowledgeFiles = async () => {
  const response = await fetch('/api/ui/knowledge/files');
  if (response.ok) {
    const data = await response.json();
    console.log('Knowledge files:', data.files);
    return data.files;
  }
};
```

## Implementation Details

### File Structure
- `app/ui_api.py` - Contains the core logic for UI endpoints
- `app/main.py` - Added the new endpoint routes

### Key Functions
- `send_approved_email()` - Handles email sending and ticket updates
- `get_ticket_detail()` - Retrieves ticket with original email
- `update_ticket_status()` - Updates status without email sending
- `get_knowledge_files_ui()` - Retrieves knowledge files in UI format

### Error Handling
All endpoints include comprehensive error handling for:
- Invalid ticket IDs
- Gmail API errors
- Authentication failures
- Network errors
- Database errors

### Logging
All operations are logged for debugging and monitoring:
- Email sending success/failure
- Label application
- Feedback recording
- Status updates

## Testing

You can test the new endpoints using the FastAPI auto-generated docs at:
`http://127.0.0.1:8000/docs`

Look for the new endpoints under the "UI Integration" section.
