import { useState } from 'react'
import { ArrowLeft, Send, Edit2, Check, X, MessageSquare } from 'lucide-react'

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

interface TicketReviewProps {
  ticket: Ticket
  onBack: () => void
  onTicketUpdated: () => void
}

export default function TicketReview({ ticket, onBack, onTicketUpdated }: TicketReviewProps) {
  const [editedReply, setEditedReply] = useState(ticket.draft_reply)
  const [isEditing, setIsEditing] = useState(false)
  const [comment, setComment] = useState('')
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [submitStatus, setSubmitStatus] = useState<'idle' | 'success' | 'error'>('idle')

  const getPriorityColor = (priority: string) => {
    switch (priority) {
      case 'Urgent': return 'bg-red-100 text-red-800'
      case 'High': return 'bg-orange-100 text-orange-800'
      case 'Medium': return 'bg-yellow-100 text-yellow-800'
      case 'Low': return 'bg-gray-100 text-gray-800'
      default: return 'bg-gray-100 text-gray-800'
    }
  }

  const getSentimentColor = (sentiment: string) => {
    switch (sentiment) {
      case 'Positive': return 'bg-green-100 text-green-800'
      case 'Negative': return 'bg-red-100 text-red-800'
      case 'Neutral': return 'bg-gray-100 text-gray-800'
      default: return 'bg-gray-100 text-gray-800'
    }
  }

  const handleApprove = async () => {
    setIsSubmitting(true)
    setSubmitStatus('idle')

    try {
      const response = await fetch('/api/ui/send-approved-email', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          ticket_id: ticket.id,
          approved_reply: editedReply,
          notes: comment || 'Approved by human',
          corrected_category: ticket.category,
          corrected_priority: ticket.priority,
          corrected_sentiment: ticket.sentiment,
        }),
      })

      if (response.ok) {
        setSubmitStatus('success')
        setTimeout(() => {
          onTicketUpdated()
          onBack()
        }, 1500)
      } else {
        setSubmitStatus('error')
      }
    } catch (error) {
      console.error('Error approving ticket:', error)
      setSubmitStatus('error')
    } finally {
      setIsSubmitting(false)
    }
  }

  const handleRequestChanges = async () => {
    setIsSubmitting(true)
    setSubmitStatus('idle')

    try {
      // For request changes, we just update the status without sending email
      const response = await fetch(`/api/ui/tickets/${ticket.id}/status`, {
        method: 'PATCH',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          status: 'pending_changes',
          notes: comment || 'Changes requested by human',
        }),
      })

      if (response.ok) {
        setSubmitStatus('success')
        setTimeout(() => {
          onTicketUpdated()
          onBack()
        }, 1500)
      } else {
        setSubmitStatus('error')
      }
    } catch (error) {
      console.error('Error requesting changes:', error)
      setSubmitStatus('error')
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <button
          onClick={onBack}
          className="flex items-center text-gray-600 hover:text-gray-900 transition-colors"
        >
          <ArrowLeft className="h-5 w-5 mr-2" />
          Back to Tickets
        </button>
        <div className="flex items-center space-x-2">
          <span className={`inline-flex items-center px-3 py-1 rounded-full text-sm font-medium ${getPriorityColor(ticket.priority)}`}>
            {ticket.priority}
          </span>
          <span className={`inline-flex items-center px-3 py-1 rounded-full text-sm font-medium ${getSentimentColor(ticket.sentiment)}`}>
            {ticket.sentiment}
          </span>
        </div>
      </div>

      {/* Ticket Details */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Original Email */}
        <div className="bg-white rounded-lg shadow">
          <div className="p-6 border-b border-gray-200">
            <h3 className="text-lg font-semibold text-gray-900">Original Email</h3>
          </div>
          <div className="p-6 space-y-4">
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">From</label>
              <p className="text-gray-900">{ticket.customer_email}</p>
            </div>
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">Subject</label>
              <p className="text-gray-900">{ticket.subject}</p>
            </div>
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">Category</label>
              <p className="text-gray-900">{ticket.category}</p>
            </div>
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">Summary</label>
              <p className="text-gray-900">{ticket.summary}</p>
            </div>
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">AI Confidence</label>
              <div className="flex items-center space-x-2">
                <div className="flex-1 bg-gray-200 rounded-full h-2">
                  <div
                    className="bg-blue-600 h-2 rounded-full"
                    style={{ width: `${ticket.confidence * 100}%` }}
                  ></div>
                </div>
                <span className="text-sm text-gray-600">{(ticket.confidence * 100).toFixed(0)}%</span>
              </div>
            </div>
            <div className="pt-4 border-t border-gray-200">
              <label className="block text-sm font-medium text-gray-700 mb-1">Created</label>
              <p className="text-sm text-gray-500">{new Date(ticket.created_at).toLocaleString()}</p>
            </div>
          </div>
        </div>

        {/* Draft Reply */}
        <div className="bg-white rounded-lg shadow">
          <div className="p-6 border-b border-gray-200 flex items-center justify-between">
            <h3 className="text-lg font-semibold text-gray-900">Draft Reply</h3>
            <button
              onClick={() => setIsEditing(!isEditing)}
              className="flex items-center text-blue-600 hover:text-blue-800 transition-colors"
            >
              {isEditing ? (
                <>
                  <Check className="h-4 w-4 mr-1" />
                  Done Editing
                </>
              ) : (
                <>
                  <Edit2 className="h-4 w-4 mr-1" />
                  Edit Reply
                </>
              )}
            </button>
          </div>
          <div className="p-6">
            {isEditing ? (
              <textarea
                value={editedReply}
                onChange={(e) => setEditedReply(e.target.value)}
                className="w-full h-64 p-4 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-transparent resize-none"
                placeholder="Edit the draft reply..."
              />
            ) : (
              <div className="h-64 p-4 bg-gray-50 rounded-lg overflow-y-auto">
                <p className="text-gray-900 whitespace-pre-wrap">{editedReply}</p>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Comment Section */}
      <div className="bg-white rounded-lg shadow">
        <div className="p-6 border-b border-gray-200">
          <h3 className="text-lg font-semibold text-gray-900 flex items-center">
            <MessageSquare className="h-5 w-5 mr-2" />
            Add Comment (Optional)
          </h3>
        </div>
        <div className="p-6">
          <textarea
            value={comment}
            onChange={(e) => setComment(e.target.value)}
            className="w-full h-32 p-4 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-transparent resize-none"
            placeholder="Add any notes or comments about this ticket..."
          />
        </div>
      </div>

      {/* Action Buttons */}
      <div className="flex items-center justify-between bg-white rounded-lg shadow p-6">
        <div className="text-sm text-gray-600">
          {isSubmitting ? (
            <span className="flex items-center">
              <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-blue-600 mr-2"></div>
              Processing...
            </span>
          ) : submitStatus === 'success' ? (
            <span className="flex items-center text-green-600">
              <Check className="h-4 w-4 mr-2" />
              Successfully submitted!
            </span>
          ) : submitStatus === 'error' ? (
            <span className="flex items-center text-red-600">
              <X className="h-4 w-4 mr-2" />
              Error submitting. Please try again.
            </span>
          ) : (
            'Review the draft and approve or request changes'
          )}
        </div>
        <div className="flex items-center space-x-4">
          <button
            onClick={handleRequestChanges}
            disabled={isSubmitting || submitStatus === 'success'}
            className="flex items-center px-6 py-3 bg-gray-100 text-gray-700 rounded-lg hover:bg-gray-200 transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
          >
            <Edit2 className="h-4 w-4 mr-2" />
            Request Changes
          </button>
          <button
            onClick={handleApprove}
            disabled={isSubmitting || submitStatus === 'success'}
            className="flex items-center px-6 py-3 bg-blue-600 text-white rounded-lg hover:bg-blue-700 transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
          >
            <Send className="h-4 w-4 mr-2" />
            Approve & Send
          </button>
        </div>
      </div>
    </div>
  )
}
