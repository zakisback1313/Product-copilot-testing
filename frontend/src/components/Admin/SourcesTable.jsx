import React from 'react'
import RefreshButton from './RefreshButton.jsx'

/**
 * Props:
 *   sources {SourceStatus[]}
 *   refreshingSource {string|null}
 *   onRefresh {function}
 *   lastUpdated {Date|null}
 *   error {string|null}
 */
export default function SourcesTable({ sources, refreshingSource, onRefresh, lastUpdated, error }) {
  const allHealthy = sources && sources.length > 0 && sources.every((s) => s.status !== 'FAILED')

  return (
    <div>
      {error && (
        <div className="mb-3 bg-red-50 border border-red-200 text-red-700 px-3 py-2 rounded text-sm">
          {error}
        </div>
      )}

      {allHealthy && (
        <div
          className="mb-3 bg-green-50 border border-green-200 text-green-700 px-3 py-2 rounded text-sm"
          data-testid="sources-all-healthy-banner"
        >
          All sources are healthy.
        </div>
      )}

      <div className="overflow-x-auto">
        <table className="w-full text-sm border-collapse" data-testid="sources-table">
          <thead>
            <tr className="bg-gray-100 text-gray-600 text-left">
              <th className="px-3 py-2 font-medium">Source</th>
              <th className="px-3 py-2 font-medium">Last Run</th>
              <th className="px-3 py-2 font-medium">Status</th>
              <th className="px-3 py-2 font-medium">Records</th>
              <th className="px-3 py-2 font-medium">Freshness</th>
              <th className="px-3 py-2 font-medium">Error</th>
              <th className="px-3 py-2 font-medium">Actions</th>
            </tr>
          </thead>
          <tbody>
            {(!sources || sources.length === 0) && (
              <tr>
                <td colSpan={7} className="text-center py-6 text-gray-400">
                  No sources available.
                </td>
              </tr>
            )}
            {sources && sources.map((source) => {
              const isFailed = source.status === 'FAILED'
              const isRunning = source.status === 'RUNNING' || refreshingSource === source.source_name
              const rowClass = isFailed ? 'bg-red-50' : ''

              return (
                <tr
                  key={source.source_name}
                  className={`border-t border-gray-200 ${rowClass}`}
                  data-testid={`sources-table-row-${source.source_name}`}
                >
                  <td className="px-3 py-2 font-medium text-gray-800">{source.source_name}</td>
                  <td className="px-3 py-2 text-gray-600">
                    {source.last_run_at
                      ? new Date(source.last_run_at).toLocaleString()
                      : '—'}
                  </td>
                  <td className="px-3 py-2">
                    <span
                      className={`px-2 py-0.5 rounded text-xs font-medium ${
                        isFailed
                          ? 'bg-red-100 text-red-700'
                          : isRunning
                          ? 'bg-yellow-100 text-yellow-700'
                          : source.status === 'SUCCESS'
                          ? 'bg-green-100 text-green-700'
                          : 'bg-gray-100 text-gray-600'
                      }`}
                    >
                      {source.status || '—'}
                    </span>
                  </td>
                  <td className="px-3 py-2 text-gray-600">{source.record_count ?? '—'}</td>
                  <td className="px-3 py-2 text-gray-600">
                    {source.freshness_hours != null
                      ? `${source.freshness_hours}h ago`
                      : '—'}
                  </td>
                  <td className="px-3 py-2 text-red-600 text-xs max-w-xs truncate">
                    {source.error_message || '—'}
                  </td>
                  <td className="px-3 py-2">
                    <RefreshButton
                      sourceName={source.source_name}
                      isDisabled={isRunning}
                      disabledReason={
                        isRunning ? 'Source is currently running or was recently refreshed.' : null
                      }
                      onClick={onRefresh}
                    />
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>

      {lastUpdated && (
        <p className="mt-2 text-xs text-gray-400" data-testid="sources-last-updated">
          Last updated: {lastUpdated.toLocaleTimeString()}
        </p>
      )}
    </div>
  )
}
