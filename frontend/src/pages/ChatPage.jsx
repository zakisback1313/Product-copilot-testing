import React, { useState, useRef, useEffect } from 'react'
import ChatWindow from '../components/Chat/ChatWindow.jsx'
import { submitQuery } from '../api.js'

function generateId() {
  return crypto.randomUUID()
}

const PROGRESS_DELAY_MS = 5000

export default function ChatPage() {
  const [messages, setMessages] = useState([])
  const [currentInput, setCurrentInput] = useState('')
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [progressVisible, setProgressVisible] = useState(false)
  const progressTimerRef = useRef(null)

  // Cleanup timer on unmount
  useEffect(() => {
    return () => {
      if (progressTimerRef.current) clearTimeout(progressTimerRef.current)
    }
  }, [])

  async function handleSubmit() {
    const trimmed = currentInput.trim()
    if (!trimmed || isSubmitting) return
    if (trimmed.length > 500) return

    const userMessage = { id: generateId(), role: 'user', text: trimmed }
    setMessages((prev) => [...prev, userMessage])
    setCurrentInput('')
    setIsSubmitting(true)
    setProgressVisible(false)

    // Show progress message after 5 seconds (DP-UI-01)
    progressTimerRef.current = setTimeout(() => {
      setProgressVisible(true)
    }, PROGRESS_DELAY_MS)

    const { data, error } = await submitQuery({ query: trimmed })

    clearTimeout(progressTimerRef.current)
    progressTimerRef.current = null
    setProgressVisible(false)
    setIsSubmitting(false)

    if (error) {
      const errorMessage = {
        id: generateId(),
        role: 'assistant',
        text: '',
        response_text: null,
        citations: [],
        freshness_warnings: [],
        error,
      }
      setMessages((prev) => [...prev, errorMessage])
    } else {
      const assistantMessage = {
        id: generateId(),
        role: 'assistant',
        text: data.response_text || '',
        response_text: data.response_text || '',
        citations: data.citations || [],
        freshness_warnings: data.freshness_warnings || [],
        error: null,
      }
      setMessages((prev) => [...prev, assistantMessage])
    }
  }

  // STR-024: clicking a previous query pre-fills the input
  function handleHistoryClick(text) {
    setCurrentInput(text)
  }

  return (
    <div className="flex flex-col" style={{ height: 'calc(100vh - 57px)' }}>
      <ChatWindow
        messages={messages}
        currentInput={currentInput}
        isSubmitting={isSubmitting}
        progressVisible={progressVisible}
        onSubmit={handleSubmit}
        onInputChange={setCurrentInput}
        onHistoryClick={handleHistoryClick}
      />
    </div>
  )
}
