import { useState, useEffect } from 'react'
import Dashboard from './components/Dashboard'
import TicketList from './components/TicketList'
import TicketReview from './components/TicketReview'
import KnowledgeBase from './components/KnowledgeBase'

type View = 'dashboard' | 'tickets' | 'review' | 'knowledge'

interface Ticket {
  id: string
  gmail_message_id: string
  customer_email: string
  subject: string
  category: string
  priority: string
  sentiment: string
  summary: string
  draft_reply: string
  confidence: number
  requires_human: boolean
  status: string
  action_taken: string
  created_at: string
  updated_at: string
}

function App() {
  const [currentView, setCurrentView] = useState<View>('dashboard')
  const [selectedTicket, setSelectedTicket] = useState<Ticket | null>(null)
  const [tickets, setTickets] = useState<Ticket[]>([])
  const [loading, setLoading] = useState(true)

  const fetchTickets = async () => {
    try {
      const response = await fetch('/api/agent/tickets?limit=100')
      const data = await response.json()
      setTickets(data)
    } catch (error) {
      console.error('Failed to fetch tickets:', error)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    fetchTickets()
  }, [])

  const handleViewTicket = (ticket: Ticket) => {
    setSelectedTicket(ticket)
    setCurrentView('review')
  }

  const handleBackToTickets = () => {
    setSelectedTicket(null)
    setCurrentView('tickets')
  }

  const handleTicketUpdated = () => {
    fetchTickets()
  }

  return (
    <div className="min-h-screen bg-gray-50">
      <nav className="bg-white shadow-sm border-b">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="flex justify-between h-16">
            <div className="flex items-center">
              <h1 className="text-xl font-bold text-gray-900">BPO Support Dashboard</h1>
            </div>
            <div className="flex items-center space-x-4">
              <button
                onClick={() => setCurrentView('dashboard')}
                className={`px-3 py-2 rounded-md text-sm font-medium ${
                  currentView === 'dashboard'
                    ? 'bg-blue-100 text-blue-700'
                    : 'text-gray-700 hover:bg-gray-100'
                }`}
              >
                Dashboard
              </button>
              <button
                onClick={() => setCurrentView('tickets')}
                className={`px-3 py-2 rounded-md text-sm font-medium ${
                  currentView === 'tickets'
                    ? 'bg-blue-100 text-blue-700'
                    : 'text-gray-700 hover:bg-gray-100'
                }`}
              >
                Escalated Tickets
              </button>
              <button
                onClick={() => setCurrentView('knowledge')}
                className={`px-3 py-2 rounded-md text-sm font-medium ${
                  currentView === 'knowledge'
                    ? 'bg-blue-100 text-blue-700'
                    : 'text-gray-700 hover:bg-gray-100'
                }`}
              >
                Knowledge Base
              </button>
              <button
                onClick={fetchTickets}
                className="px-3 py-2 rounded-md text-sm font-medium bg-gray-100 text-gray-700 hover:bg-gray-200"
              >
                Refresh
              </button>
            </div>
          </div>
        </div>
      </nav>

      <main className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        {loading ? (
          <div className="flex justify-center items-center h-64">
            <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-blue-600"></div>
          </div>
        ) : currentView === 'dashboard' ? (
          <Dashboard tickets={tickets} onViewTicket={handleViewTicket} />
        ) : currentView === 'tickets' ? (
          <TicketList tickets={tickets} onViewTicket={handleViewTicket} />
        ) : currentView === 'knowledge' ? (
          <KnowledgeBase />
        ) : selectedTicket ? (
          <TicketReview
            ticket={selectedTicket}
            onBack={handleBackToTickets}
            onTicketUpdated={handleTicketUpdated}
          />
        ) : null}
      </main>
    </div>
  )
}

export default App
