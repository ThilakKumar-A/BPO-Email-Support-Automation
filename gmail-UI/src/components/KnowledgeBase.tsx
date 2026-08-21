import { useState, useEffect } from 'react'
import { Upload, FileText, Trash2, CheckCircle, AlertCircle, Loader2 } from 'lucide-react'

interface KnowledgeFile {
  id: string
  file_name: string
  chunk_count: number
  created_at: string
}

export default function KnowledgeBase() {
  const [files, setFiles] = useState<KnowledgeFile[]>([])
  const [uploading, setUploading] = useState(false)
  const [uploadStatus, setUploadStatus] = useState<'idle' | 'success' | 'error'>('idle')
  const [uploadMessage, setUploadMessage] = useState('')
  const [selectedFile, setSelectedFile] = useState<File | null>(null)
  const [chunkSentences, setChunkSentences] = useState(8)
  const [overlapSentences, setOverlapSentences] = useState(1)
  const [loading, setLoading] = useState(true)

  const fetchKnowledgeFiles = async () => {
    try {
      const response = await fetch('/api/ui/knowledge/files')
      if (response.ok) {
        const data = await response.json()
        setFiles(data.files || [])
      }
    } catch (error) {
      console.error('Failed to fetch knowledge files:', error)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    fetchKnowledgeFiles()
  }, [])

  const handleFileSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files[0]) {
      setSelectedFile(e.target.files[0])
      setUploadStatus('idle')
      setUploadMessage('')
    }
  }

  const handleUpload = async () => {
    if (!selectedFile) {
      setUploadStatus('error')
      setUploadMessage('Please select a file to upload')
      return
    }

    setUploading(true)
    setUploadStatus('idle')
    setUploadMessage('')

    try {
      const formData = new FormData()
      formData.append('file', selectedFile)
      formData.append('chunk_sentences', chunkSentences.toString())
      formData.append('overlap_sentences', overlapSentences.toString())

      const response = await fetch('/api/knowledge/files', {
        method: 'POST',
        body: formData,
      })

      if (response.ok) {
        const result = await response.json()
        setUploadStatus('success')
        setUploadMessage(`Successfully uploaded "${selectedFile.name}" with ${result.chunk_count} chunks`)
        setSelectedFile(null)
        // Reset file input
        const fileInput = document.getElementById('file-upload') as HTMLInputElement
        if (fileInput) fileInput.value = ''
        // Refresh the file list
        await fetchKnowledgeFiles()
      } else {
        const error = await response.json()
        setUploadStatus('error')
        setUploadMessage(error.detail || 'Failed to upload file')
      }
    } catch (error) {
      console.error('Error uploading file:', error)
      setUploadStatus('error')
      setUploadMessage('Failed to upload file. Please try again.')
    } finally {
      setUploading(false)
    }
  }

  const handleDelete = async (fileId: string) => {
    if (!confirm('Are you sure you want to delete this knowledge file?')) {
      return
    }

    try {
      // Note: The existing API doesn't have a delete endpoint, so we'll just show a message
      alert('Delete functionality requires backend API endpoint. File ID: ' + fileId)
    } catch (error) {
      console.error('Error deleting file:', error)
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-bold text-gray-900">Knowledge Base</h2>
        <p className="text-gray-600 mt-1">Upload and manage knowledge base files for AI-powered email responses</p>
      </div>

      {/* Upload Section */}
      <div className="bg-white rounded-lg shadow p-6">
        <h3 className="text-lg font-semibold text-gray-900 mb-4">Upload New File</h3>
        
        <div className="space-y-4">
          {/* File Selection */}
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-2">Select File</label>
            <div className="flex items-center space-x-4">
              <input
                id="file-upload"
                type="file"
                onChange={handleFileSelect}
                accept=".txt,.md,.pdf,.doc,.docx"
                className="block w-full text-sm text-gray-500
                  file:mr-4 file:py-2 file:px-4
                  file:rounded-full file:border-0
                  file:text-sm file:font-semibold
                  file:bg-blue-50 file:text-blue-700
                  hover:file:bg-blue-100
                "
              />
            </div>
            {selectedFile && (
              <div className="mt-2 flex items-center text-sm text-gray-600">
                <FileText className="h-4 w-4 mr-2" />
                {selectedFile.name} ({(selectedFile.size / 1024).toFixed(1)} KB)
              </div>
            )}
          </div>

          {/* Chunk Settings */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-2">
                Chunk Sentences: {chunkSentences}
              </label>
              <input
                type="range"
                min="1"
                max="50"
                value={chunkSentences}
                onChange={(e) => setChunkSentences(parseInt(e.target.value))}
                className="w-full"
              />
              <p className="text-xs text-gray-500 mt-1">Number of sentences per chunk</p>
            </div>
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-2">
                Overlap Sentences: {overlapSentences}
              </label>
              <input
                type="range"
                min="0"
                max="10"
                value={overlapSentences}
                onChange={(e) => setOverlapSentences(parseInt(e.target.value))}
                className="w-full"
              />
              <p className="text-xs text-gray-500 mt-1">Sentence overlap between chunks</p>
            </div>
          </div>

          {/* Upload Button */}
          <button
            onClick={handleUpload}
            disabled={!selectedFile || uploading}
            className="flex items-center justify-center px-6 py-3 bg-blue-600 text-white rounded-lg hover:bg-blue-700 transition-colors disabled:opacity-50 disabled:cursor-not-allowed w-full md:w-auto"
          >
            {uploading ? (
              <>
                <Loader2 className="h-4 w-4 mr-2 animate-spin" />
                Uploading...
              </>
            ) : (
              <>
                <Upload className="h-4 w-4 mr-2" />
                Upload File
              </>
            )}
          </button>

          {/* Upload Status */}
          {uploadStatus !== 'idle' && (
            <div className={`flex items-center p-4 rounded-lg ${
              uploadStatus === 'success' ? 'bg-green-50 text-green-800' : 'bg-red-50 text-red-800'
            }`}>
              {uploadStatus === 'success' ? (
                <CheckCircle className="h-5 w-5 mr-2" />
              ) : (
                <AlertCircle className="h-5 w-5 mr-2" />
              )}
              {uploadMessage}
            </div>
          )}
        </div>
      </div>

      {/* Files List */}
      <div className="bg-white rounded-lg shadow">
        <div className="p-6 border-b border-gray-200">
          <h3 className="text-lg font-semibold text-gray-900">Knowledge Files</h3>
          <p className="text-gray-600 text-sm mt-1">
            {files.length} file{files.length !== 1 ? 's' : ''} in knowledge base
          </p>
        </div>
        
        {loading ? (
          <div className="p-12 flex justify-center">
            <Loader2 className="h-8 w-8 animate-spin text-gray-400" />
          </div>
        ) : files.length === 0 ? (
          <div className="p-12 text-center">
            <FileText className="h-12 w-12 text-gray-400 mx-auto mb-4" />
            <p className="text-gray-600">No knowledge files uploaded yet</p>
            <p className="text-gray-500 text-sm mt-1">Upload a file above to get started</p>
          </div>
        ) : (
          <div className="divide-y divide-gray-200">
            {files.map((file) => (
              <div key={file.id} className="p-4 hover:bg-gray-50 transition-colors">
                <div className="flex items-center justify-between">
                  <div className="flex items-center space-x-3">
                    <FileText className="h-5 w-5 text-gray-400" />
                    <div>
                      <p className="text-sm font-medium text-gray-900">{file.file_name}</p>
                      <p className="text-xs text-gray-500">
                        {file.chunk_count} chunks • Uploaded {new Date(file.created_at).toLocaleDateString()}
                      </p>
                    </div>
                  </div>
                  <button
                    onClick={() => handleDelete(file.id)}
                    className="p-2 text-gray-400 hover:text-red-600 transition-colors"
                    title="Delete file"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Info Section */}
      <div className="bg-blue-50 rounded-lg p-6">
        <h4 className="text-sm font-semibold text-blue-900 mb-2">About Knowledge Base</h4>
        <ul className="text-sm text-blue-800 space-y-1">
          <li>• Upload SOPs, FAQs, and documentation to improve AI responses</li>
          <li>• Files are chunked and indexed for semantic search</li>
          <li>• The AI uses this knowledge to draft accurate responses</li>
          <li>• Supported formats: TXT, MD, PDF, DOC, DOCX</li>
        </ul>
      </div>
    </div>
  )
}
