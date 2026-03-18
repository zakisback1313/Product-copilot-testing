import React from 'react'

/**
 * Props:
 *   warnings {Array<{ source_name: string, last_run_at: string|null }>}
 */
export default function FreshnessWarning({ warnings }) {
  if (!warnings || warnings.length === 0) return null

  const names = warnings.map((w) => w.source_name).join(', ')

  return (
    <div
      className="flex items-start gap-2 bg-amber-50 border border-amber-300 rounded px-3 py-2 text-amber-800 text-sm"
      role="alert"
      data-testid="freshness-warning-banner"
    >
      <svg
        className="h-4 w-4 mt-0.5 flex-shrink-0 text-amber-500"
        xmlns="http://www.w3.org/2000/svg"
        viewBox="0 0 20 20"
        fill="currentColor"
        aria-hidden="true"
      >
        <path
          fillRule="evenodd"
          d="M8.485 2.495c.673-1.167 2.357-1.167 3.03 0l6.28 10.875c.673 1.167-.17 2.625-1.516 2.625H3.72c-1.347 0-2.189-1.458-1.515-2.625L8.485 2.495zM10 5a.75.75 0 01.75.75v3.5a.75.75 0 01-1.5 0v-3.5A.75.75 0 0110 5zm0 9a1 1 0 100-2 1 1 0 000 2z"
          clipRule="evenodd"
        />
      </svg>
      <span>
        <strong>Data may be stale</strong> for: {names}. Results may not reflect the latest information.
      </span>
    </div>
  )
}
