import React from 'react'

/**
 * Props:
 *   citations {Array<{ index: number, source_name: string, title: string|null, url: string|null, available: boolean }>}
 *   sourcesSection {string} — raw sources text (unused when citations array provided)
 */
export default function CitationPanel({ citations, sourcesSection }) {
  if (!citations || citations.length === 0) return null

  return (
    <div className="mt-3 border-t border-gray-200 pt-2" data-testid="citation-panel">
      <h4 className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-1">Sources</h4>
      <ol className="space-y-1">
        {citations.map((c, i) => (
          <li
            key={c.index ?? i}
            className="text-xs text-gray-600 flex gap-1"
            data-testid={`citation-item-${i + 1}`}
          >
            <span className="font-medium text-gray-700">[{c.index ?? i + 1}]</span>
            {c.available === false ? (
              <span className="italic text-gray-400">(source no longer available)</span>
            ) : c.url ? (
              <a
                href={c.url}
                target="_blank"
                rel="noopener noreferrer"
                className="text-blue-600 hover:underline"
              >
                {c.title || c.source_name || c.url}
              </a>
            ) : (
              <span>{c.title || c.source_name || 'Unknown source'}</span>
            )}
          </li>
        ))}
      </ol>
    </div>
  )
}
