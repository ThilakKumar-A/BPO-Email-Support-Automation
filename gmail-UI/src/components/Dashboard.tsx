import { Mail, AlertTriangle, CheckCircle, Clock, TrendingUp } from 'lucide-react'

interface Ticket {
  id: string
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
}

interface DashboardProps {
  tickets: Ticket[]
  onViewTicket: (ticket: Ticket) => void
}

export default function Dashboard({ tickets, onViewTicket }: DashboardProps) {
  const escalatedTickets = tickets.filter(t => t.requires_human || t.status === 'escalated')
  const resolvedTickets = tickets.filter(t => t.status === 'resolved')
  const autoReplied = tickets.filter(t => t.action_taken === 'auto_replied')
  const avgConfidence = tickets.length > 0
    ? (tickets.reduce((sum, t) => sum + t.confidence, 0) / tickets.length * 100).toFixed(1)
    : '0'

  const categoryCounts = tickets.reduce((acc, ticket) => {
    acc[ticket.category] = (acc[ticket.category] || 0) + 1
    return acc
  }, {} as Record<string, number>)

  const priorityCounts = tickets.reduce((acc, ticket) => {
    acc[ticket.priority] = (acc[ticket.priority] || 0) + 1
    return acc
  }, {} as Record<string, number>)

  const sentimentCounts = tickets.reduce((acc, ticket) => {
    acc[ticket.sentiment] = (acc[ticket.sentiment] || 0) + 1
    return acc
  }, {} as Record<string, number>)

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-bold text-gray-900">Dashboard Overview</h2>
        <p className="text-gray-600 mt-1">Monitor your BPO support email operations</p>
      </div>

      {/* Summary Cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
        <div className="bg-white rounded-lg shadow p-6 border-l-4 border-blue-500">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-sm font-medium text-gray-600">Total Tickets</p>
              <p className="text-3xl font-bold text-gray-900 mt-2">{tickets.length}</p>
            </div>
            <Mail className="h-8 w-8 text-blue-500" />
          </div>
        </div>

        <div className="bg-white rounded-lg shadow p-6 border-l-4 border-red-500">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-sm font-medium text-gray-600">Escalated</p>
              <p className="text-3xl font-bold text-gray-900 mt-2">{escalatedTickets.length}</p>
            </div>
            <AlertTriangle className="h-8 w-8 text-red-500" />
          </div>
        </div>

        <div className="bg-white rounded-lg shadow p-6 border-l-4 border-green-500">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-sm font-medium text-gray-600">Resolved</p>
              <p className="text-3xl font-bold text-gray-900 mt-2">{resolvedTickets.length}</p>
            </div>
            <CheckCircle className="h-8 w-8 text-green-500" />
          </div>
        </div>

        <div className="bg-white rounded-lg shadow p-6 border-l-4 border-purple-500">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-sm font-medium text-gray-600">Auto-Replied</p>
              <p className="text-3xl font-bold text-gray-900 mt-2">{autoReplied.length}</p>
            </div>
            <TrendingUp className="h-8 w-8 text-purple-500" />
          </div>
        </div>
      </div>

      {/* Additional Stats */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="bg-white rounded-lg shadow p-6">
          <h3 className="text-lg font-semibold text-gray-900 mb-4">Categories</h3>
          <div className="space-y-3">
            {Object.entries(categoryCounts).map(([category, count]) => (
              <div key={category} className="flex justify-between items-center">
                <span className="text-gray-700">{category}</span>
                <span className="font-semibold text-gray-900">{count}</span>
              </div>
            ))}
            {Object.keys(categoryCounts).length === 0 && (
              <p className="text-gray-500 text-sm">No data available</p>
            )}
          </div>
        </div>

        <div className="bg-white rounded-lg shadow p-6">
          <h3 className="text-lg font-semibold text-gray-900 mb-4">Priorities</h3>
          <div className="space-y-3">
            {Object.entries(priorityCounts).map(([priority, count]) => (
              <div key={priority} className="flex justify-between items-center">
                <span className="text-gray-700">{priority}</span>
                <span className="font-semibold text-gray-900">{count}</span>
              </div>
            ))}
            {Object.keys(priorityCounts).length === 0 && (
              <p className="text-gray-500 text-sm">No data available</p>
            )}
          </div>
        </div>

        <div className="bg-white rounded-lg shadow p-6">
          <h3 className="text-lg font-semibold text-gray-900 mb-4">Sentiments</h3>
          <div className="space-y-3">
            {Object.entries(sentimentCounts).map(([sentiment, count]) => (
              <div key={sentiment} className="flex justify-between items-center">
                <span className="text-gray-700">{sentiment}</span>
                <span className="font-semibold text-gray-900">{count}</span>
              </div>
            ))}
            {Object.keys(sentimentCounts).length === 0 && (
              <p className="text-gray-500 text-sm">No data available</p>
            )}
          </div>
        </div>
      </div>

      {/* Average Confidence */}
      <div className="bg-white rounded-lg shadow p-6">
        <div className="flex items-center justify-between">
          <div>
            <h3 className="text-lg font-semibold text-gray-900">Average AI Confidence</h3>
            <p className="text-gray-600 text-sm mt-1">Overall confidence score across all tickets</p>
          </div>
          <div className="text-right">
            <p className="text-4xl font-bold text-blue-600">{avgConfidence}%</p>
          </div>
        </div>
      </div>

      {/* Recent Escalated Tickets */}
      {escalatedTickets.length > 0 && (
        <div className="bg-white rounded-lg shadow">
          <div className="p-6 border-b border-gray-200">
            <h3 className="text-lg font-semibold text-gray-900">Recent Escalated Tickets</h3>
            <p className="text-gray-600 text-sm mt-1">Tickets requiring human review</p>
          </div>
          <div className="divide-y divide-gray-200">
            {escalatedTickets.slice(0, 5).map((ticket) => (
              <div
                key={ticket.id}
                className="p-4 hover:bg-gray-50 cursor-pointer transition-colors"
                onClick={() => onViewTicket(ticket)}
              >
                <div className="flex items-start justify-between">
                  <div className="flex-1 min-w-0">
                    <p className="text-sm font-medium text-gray-900 truncate">{ticket.subject}</p>
                    <p className="text-sm text-gray-500 truncate">{ticket.customer_email}</p>
                    <p className="text-xs text-gray-400 mt-1">{ticket.summary}</p>
                  </div>
                  <div className="ml-4 flex items-center space-x-2">
                    <span className={`inline-flex items-center px-2 py-1 rounded text-xs font-medium ${
                      ticket.priority === 'Urgent' ? 'bg-red-100 text-red-800' :
                      ticket.priority === 'High' ? 'bg-orange-100 text-orange-800' :
                      ticket.priority === 'Medium' ? 'bg-yellow-100 text-yellow-800' :
                      'bg-gray-100 text-gray-800'
                    }`}>
                      {ticket.priority}
                    </span>
                    <Clock className="h-4 w-4 text-gray-400" />
                  </div>
                </div>
              </div>
            ))}
          </div>
          <div className="p-4 border-t border-gray-200">
            <button
              onClick={() => onViewTicket(escalatedTickets[0])}
              className="w-full text-center text-sm text-blue-600 hover:text-blue-800 font-medium"
            >
              View All Escalated Tickets →
            </button>
          </div>
        </div>
      )}
    </div>
  )
}
