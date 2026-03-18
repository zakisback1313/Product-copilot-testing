import React, { useRef, useEffect } from 'react'
import MessageBubble from './MessageBubble.jsx'
import LoadingIndicator from '../shared/LoadingIndicator.jsx'
import ChatInput from './ChatInput.jsx'

/**
 * Props:
 *   messages {Message[]}
 *   currentInput {string}
 *   isSubmitting {boolean}
 *   progressVisible {boolean}
 *   onSubmit {function}
 *   onInputChange {function}
 *   onHistoryClick {function}
 */
export default function ChatWindow({
  messages,
  currentInput,
  isSubmitting,
  progressVisible,
  onSubmit,
  onInputChange,
  onHistoryClick,
}) {
  const bottomRef = useRef(null)

  // Auto-scroll to bottom whenever messages or loading state changes
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, isSubmitting])

  return (
    <div className="flex flex-col h-full" data-testid="chat-window-container">
      <div
        className="flex-1 overflow-y-auto px-4 py-4 space-y-4"
        role="log"
        aria-live="polite"
        aria-label="Chat messages"
        data-testid="chat-message-list"
      >
        {messages.length === 0 && (
          <div className="text-center text-gray-400 mt-16">
            <p className="text-lg">Ask about your product data</p>
            <p className="text-sm mt-1">e.g. "What are the top customer-requested features this quarter?"</p>
          </div>
        )}
        {messages.map((msg) => (
          <MessageBubble key={msg.id} message={msg} onHistoryClick={onHistoryClick} />
        ))}
        {isSubmitting && <LoadingIndicator progressVisible={progressVisible} />}
        <div ref={bottomRef} />
      </div>
      <ChatInput
        value={currentInput}
        disabled={isSubmitting}
        onSubmit={onSubmit}
        onChange={onInputChange}
      />
    </div>
  )
}
