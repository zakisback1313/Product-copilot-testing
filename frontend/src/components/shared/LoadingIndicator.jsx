import React from 'react'

/**
 * Props:
 *   progressVisible {boolean} — when false shows spinner; when true shows progress message
 */
export default function LoadingIndicator({ progressVisible }) {
  if (progressVisible) {
    return (
      <div className="flex items-center gap-2 py-2 text-gray-600" data-testid="loading-progress-message">
        <span>Synthesizing insights from your data sources…</span>
      </div>
    )
  }

  return (
    <div className="flex items-center gap-2 py-2" data-testid="loading-spinner">
      <svg
        role="status"
        aria-label="Loading"
        className="animate-spin h-5 w-5 text-blue-600"
        xmlns="http://www.w3.org/2000/svg"
        fill="none"
        viewBox="0 0 24 24"
      >
        <circle
          className="opacity-25"
          cx="12"
          cy="12"
          r="10"
          stroke="currentColor"
          strokeWidth="4"
        />
        <path
          className="opacity-75"
          fill="currentColor"
          d="M4 12a8 8 0 018-8v8H4z"
        />
      </svg>
      <span className="text-gray-500 text-sm">Loading…</span>
    </div>
  )
}
