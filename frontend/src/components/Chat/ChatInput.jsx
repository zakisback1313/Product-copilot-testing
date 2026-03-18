import React from 'react'

const MAX_CHARS = 500

/**
 * Props:
 *   value {string}
 *   disabled {boolean}
 *   onSubmit {function}
 *   onChange {function}
 */
export default function ChatInput({ value, disabled, onSubmit, onChange }) {
  const isOverLimit = value.length > MAX_CHARS
  const isSubmitDisabled = disabled || value.trim().length === 0 || isOverLimit

  function handleKeyDown(e) {
    if (e.key === 'Enter' && !e.shiftKey && !isSubmitDisabled) {
      e.preventDefault()
      onSubmit()
    }
  }

  return (
    <div className="border-t border-gray-200 bg-white px-4 py-3">
      <div className="flex flex-col gap-1">
        <textarea
          className={`w-full resize-none rounded border px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 ${
            isOverLimit ? 'border-red-400' : 'border-gray-300'
          }`}
          rows={3}
          placeholder="Ask about your product roadmap, deals, or customer insights…"
          value={value}
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={handleKeyDown}
          disabled={disabled}
          data-testid="chat-input-textarea"
        />
        <div className="flex items-center justify-between">
          <span
            className={`text-xs ${isOverLimit ? 'text-red-500 font-medium' : 'text-gray-400'}`}
          >
            {value.length}/{MAX_CHARS}
          </span>
          <button
            type="button"
            onClick={onSubmit}
            disabled={isSubmitDisabled}
            className="px-4 py-1.5 bg-blue-600 text-white text-sm rounded hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed"
            data-testid="chat-input-submit-button"
          >
            Send
          </button>
        </div>
      </div>
    </div>
  )
}
