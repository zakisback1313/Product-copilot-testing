import React from 'react'

/**
 * Props:
 *   marker {string} — e.g. "1", "2"
 */
export default function CitationMarker({ marker }) {
  return (
    <sup
      className="text-blue-600 font-medium cursor-default"
      title={`Source ${marker}`}
      data-testid="citation-marker"
    >
      [{marker}]
    </sup>
  )
}
