import React from 'react'

const STALE_HOURS_THRESHOLD = 25

/**
 * Returns Tailwind colour classes for enrichment rate (BR-UI-M01–M03).
 * @param {number|null} rate — 0–100
 * @returns {{ bg: string, text: string }}
 */
function enrichmentRateColour(rate) {
  if (rate == null) return { bg: 'bg-gray-100', text: 'text-gray-600' }
  if (rate >= 80) return { bg: 'bg-green-100', text: 'text-green-700' }
  if (rate >= 60) return { bg: 'bg-yellow-100', text: 'text-yellow-700' }
  return { bg: 'bg-red-100', text: 'text-red-700' }
}

function MetricCard({ label, value, colourClasses }) {
  return (
    <div className={`rounded-lg p-4 ${colourClasses?.bg || 'bg-gray-50'} border border-gray-200`}>
      <p className="text-xs text-gray-500 uppercase tracking-wide mb-1">{label}</p>
      <p className={`text-2xl font-semibold ${colourClasses?.text || 'text-gray-800'}`}>{value ?? '—'}</p>
    </div>
  )
}

/**
 * Props:
 *   metrics {PipelineMetrics|null}
 *   isLoading {boolean}
 *   error {string|null}
 */
export default function MetricsDashboard({ metrics, isLoading, error }) {
  if (isLoading) {
    return (
      <div className="grid grid-cols-2 md:grid-cols-3 gap-4" data-testid="metrics-dashboard">
        {Array.from({ length: 6 }).map((_, i) => (
          <div key={i} className="rounded-lg p-4 bg-gray-100 animate-pulse h-20" />
        ))}
      </div>
    )
  }

  if (error) {
    return (
      <div className="bg-red-50 border border-red-200 text-red-700 px-3 py-2 rounded text-sm" data-testid="metrics-dashboard">
        {error}
      </div>
    )
  }

  if (!metrics) return null

  const enrichmentRate = metrics.enrichment_rate != null
    ? Math.round(metrics.enrichment_rate * 100)
    : null
  const rateColour = enrichmentRateColour(enrichmentRate)

  // Stale metrics banner: last_ingestion_run_at > 25 hours ago (BR-UI-M04)
  let isStale = false
  if (metrics.last_ingestion_run_at) {
    const lastRun = new Date(metrics.last_ingestion_run_at)
    const hoursAgo = (Date.now() - lastRun.getTime()) / (1000 * 60 * 60)
    isStale = hoursAgo > STALE_HOURS_THRESHOLD
  }

  return (
    <div data-testid="metrics-dashboard">
      {isStale && (
        <div
          className="mb-3 bg-amber-50 border border-amber-300 text-amber-800 px-3 py-2 rounded text-sm"
          data-testid="metrics-stale-banner"
        >
          Metrics may be outdated — last ingestion run was more than {STALE_HOURS_THRESHOLD} hours ago.
        </div>
      )}
      <div className="grid grid-cols-2 md:grid-cols-3 gap-4">
        <MetricCard label="Total Signals" value={metrics.total_signals} />
        <MetricCard label="Total Documents" value={metrics.total_documents} />
        <MetricCard
          label="Enrichment Rate"
          value={enrichmentRate != null ? `${enrichmentRate}%` : null}
          colourClasses={rateColour}
        />
        <MetricCard label="Vector Count" value={metrics.vector_count} />
        <MetricCard
          label="Avg Pipeline Duration"
          value={metrics.avg_pipeline_duration_sec != null
            ? `${metrics.avg_pipeline_duration_sec}s`
            : null}
        />
        <MetricCard label="Failed Sources" value={metrics.failed_source_count} />
      </div>
    </div>
  )
}

// Export the colour function for tests
export { enrichmentRateColour }
