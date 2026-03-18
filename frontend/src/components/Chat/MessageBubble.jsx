import React from 'react'
import CitationMarker from '../Citations/CitationMarker.jsx'
import CitationPanel from '../Citations/CitationPanel.jsx'
import FreshnessWarning from '../shared/FreshnessWarning.jsx'

/**
 * Splits response text on [n] citation markers and returns a mixed array of
 * strings and CitationMarker elements (DP-UI-05 — no dangerouslySetInnerHTML).
 * @param {string} text
 * @param {Array} citations
 * @returns {React.ReactNode[]}
 */
function renderWithCitations(text, citations) {
  if (!text) return []
  const parts = text.split(/(\[\d+\])/g)
  return parts.map((part, i) => {
    const match = part.match(/^\[(\d+)\]$/)
    if (match) {
      return <CitationMarker key={i} marker={match[1]} />
    }
    return part
  })
}

/**
 * Props:
 *   message {
 *     id: string,
 *     role: 'user'|'assistant',
 *     text: string,
 *     response_text: string|null,
 *     citations: Citation[],
 *     freshness_warnings: FreshnessWarning[],
 *     error: string|null,
 *   }
 *   onHistoryClick {function} — called with message text when user bubble clicked
 */
export default function MessageBubble({ message, onHistoryClick }) {
  if (message.role === 'user') {
    return (
      <div className="flex justify-end" data-testid="message-bubble-user">
        <div
          className="max-w-lg bg-blue-600 text-white rounded-2xl rounded-tr-sm px-4 py-2 text-sm cursor-pointer hover:bg-blue-700"
          onClick={() => onHistoryClick && onHistoryClick(message.text)}
          title="Click to re-use this query"
        >
          {message.text}
        </div>
      </div>
    )
  }

  // Assistant bubble
  const hasCitations = message.citations && message.citations.length > 0
  const hasWarnings = message.freshness_warnings && message.freshness_warnings.length > 0

  return (
    <div className="flex justify-start" data-testid="message-bubble-assistant">
      <div className="max-w-2xl bg-white border border-gray-200 rounded-2xl rounded-tl-sm px-4 py-3 text-sm shadow-sm">
        {message.error ? (
          <p className="text-red-600" data-testid="message-error-text">
            {message.error}
          </p>
        ) : (
          <>
            <div className="text-gray-800 leading-relaxed whitespace-pre-wrap">
              {renderWithCitations(message.response_text || message.text, message.citations)}
            </div>

            {!hasCitations && (
              <div
                className="mt-2 text-xs text-amber-700 bg-amber-50 border border-amber-200 rounded px-2 py-1"
                data-testid="message-no-citations-warning"
              >
                No sources were found for this response.
              </div>
            )}

            {hasWarnings && (
              <div className="mt-2">
                <FreshnessWarning warnings={message.freshness_warnings} />
              </div>
            )}

            {hasCitations && (
              <CitationPanel citations={message.citations} />
            )}
          </>
        )}
      </div>
    </div>
  )
}
