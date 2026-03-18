import React, { useState } from 'react'

const LABEL_OPTIONS = ['BUG', 'ENHANCEMENT', 'SUPPORT', 'OTHER']

/**
 * Props:
 *   items {ReviewQueueItem[]}
 *   onOverride {function(signalId, label): Promise<void>}
 *   error {string|null}
 */
export default function OverrideQueue({ items, onOverride, error }) {
  const [selections, setSelections] = useState({})
  const [submitting, setSubmitting] = useState({})

  async function handleSubmit(signalId) {
    const label = selections[signalId]
    if (!label) return
    setSubmitting((prev) => ({ ...prev, [signalId]: true }))
    await onOverride(signalId, label)
    setSubmitting((prev) => ({ ...prev, [signalId]: false }))
    setSelections((prev) => ({ ...prev, [signalId]: '' }))
  }

  if (!items || items.length === 0) {
    return (
      <div data-testid="override-queue-table">
        <p className="text-sm text-gray-500 py-4">No items in review queue.</p>
        {error && (
          <div className="mt-2 bg-red-50 border border-red-200 text-red-700 px-3 py-2 rounded text-sm">
            {error}
          </div>
        )}
      </div>
    )
  }

  return (
    <div>
      {error && (
        <div className="mb-3 bg-red-50 border border-red-200 text-red-700 px-3 py-2 rounded text-sm">
          {error}
        </div>
      )}
      <div className="overflow-x-auto">
        <table className="w-full text-sm border-collapse" data-testid="override-queue-table">
          <thead>
            <tr className="bg-gray-100 text-gray-600 text-left">
              <th className="px-3 py-2 font-medium">Signal ID</th>
              <th className="px-3 py-2 font-medium">Source</th>
              <th className="px-3 py-2 font-medium">Current Label</th>
              <th className="px-3 py-2 font-medium">Confidence</th>
              <th className="px-3 py-2 font-medium">Override</th>
            </tr>
          </thead>
          <tbody>
            {items.map((item) => (
              <tr
                key={item.signal_id}
                className="border-t border-gray-200"
                data-testid={`override-row-${item.signal_id}`}
              >
                <td className="px-3 py-2 text-gray-600 font-mono text-xs">{item.signal_id}</td>
                <td className="px-3 py-2 text-gray-600">{item.source_name}</td>
                <td className="px-3 py-2 text-gray-600">{item.label || '—'}</td>
                <td className="px-3 py-2 text-gray-600">
                  {item.confidence != null ? `${Math.round(item.confidence * 100)}%` : '—'}
                </td>
                <td className="px-3 py-2">
                  <div className="flex items-center gap-2">
                    <select
                      value={selections[item.signal_id] || ''}
                      onChange={(e) =>
                        setSelections((prev) => ({ ...prev, [item.signal_id]: e.target.value }))
                      }
                      className="border border-gray-300 rounded px-2 py-1 text-xs focus:outline-none focus:ring-1 focus:ring-blue-500"
                      data-testid={`override-select-${item.signal_id}`}
                    >
                      <option value="">Select…</option>
                      {LABEL_OPTIONS.map((opt) => (
                        <option key={opt} value={opt}>{opt}</option>
                      ))}
                    </select>
                    <button
                      type="button"
                      onClick={() => handleSubmit(item.signal_id)}
                      disabled={!selections[item.signal_id] || submitting[item.signal_id]}
                      className="px-2 py-1 text-xs bg-blue-600 text-white rounded hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed"
                      data-testid={`override-submit-${item.signal_id}`}
                    >
                      {submitting[item.signal_id] ? 'Saving…' : 'Apply'}
                    </button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
