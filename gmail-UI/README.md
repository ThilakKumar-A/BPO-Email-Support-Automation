# BPO Support Dashboard UI

A modern React-based dashboard for managing BPO support email operations with AI-powered email processing.

## Features

- **Dashboard Overview**: Real-time summary of ticket statistics including total tickets, escalated, resolved, and auto-replied counts
- **Escalated Tickets List**: Filterable list of tickets requiring human review with search and filter capabilities
- **Ticket Review Interface**: Detailed view of original email and AI-generated draft reply
- **Human Approval Workflow**: 
  - Edit draft replies before sending
  - Add comments and notes
  - Approve and send emails directly
  - Request changes for further review
- **Real-time Updates**: Automatic refresh of ticket data

## Tech Stack

- **React 18** with TypeScript
- **Vite** for fast development
- **TailwindCSS** for styling
- **Lucide React** for icons

## Prerequisites

- Node.js 18+ installed
- Backend server running on `http://127.0.0.1:8000`

## Setup

1. Install dependencies:
```bash
npm install
```

2. Start the development server:
```bash
npm run dev
```

3. Open your browser to `http://localhost:3000`

## API Integration

The UI connects to the backend API through a proxy configured in `vite.config.ts`:

- `GET /api/agent/tickets` - Fetch all tickets
- `POST /api/agent/tickets/{id}/feedback` - Submit human feedback/approval

## Usage

1. **Dashboard**: View overall statistics and recent escalated tickets
2. **Escalated Tickets**: Browse and filter tickets that need human attention
3. **Ticket Review**: 
   - Review the original email and AI-generated draft
   - Edit the draft reply if needed
   - Add optional comments
   - Click "Approve & Send" to send the email
   - Click "Request Changes" to submit corrections

## Project Structure

```
gmail-UI/
├── src/
│   ├── components/
│   │   ├── Dashboard.tsx      # Main dashboard with statistics
│   │   ├── TicketList.tsx     # List of escalated tickets
│   │   └── TicketReview.tsx   # Individual ticket review interface
│   ├── App.tsx                # Main application component
│   ├── main.tsx               # Application entry point
│   └── index.css              # Global styles with Tailwind
├── package.json
├── vite.config.ts
├── tailwind.config.js
└── tsconfig.json
```

## Build for Production

```bash
npm run build
```

The built files will be in the `dist/` directory.
