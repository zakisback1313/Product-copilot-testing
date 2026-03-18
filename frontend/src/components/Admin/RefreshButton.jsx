import React from 'react'

/**
 * Props:
 *   sourceName {string}
 *   isDisabled {boolean}
 *   disabledReason {string|null}
 *   onClick {function}
 */
export default function RefreshButton({ sourceName, isDisabled, disabledReason, onClick }) {
  return (
    <span title={isDisabled && disabledReason ? disabledReason : undefined}>
      <button
        type="button"
        onClick={() => !isDisabled && onClick(sourceName)}
        disabled={isDisabled}
        className="px-2 py-1 text-xs bg-blue-600 text-white rounded hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed"
        data-testid={`refresh-button-${sourceName}`}
      >
        Refresh
      </button>
    </span>
  )
}
