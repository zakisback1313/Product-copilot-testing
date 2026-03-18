import React, { useState, useEffect, useRef } from 'react'
import SourcesTable from '../components/Admin/SourcesTable.jsx'
import MetricsDashboard from '../components/Admin/MetricsDashboard.jsx'
import OverrideQueue from '../components/Admin/OverrideQueue.jsx'
import { getSources, getMetrics, getReviewQueue, triggerRefresh, submitOverride } from '../api.js'

const POLL_INTERVAL_MS = 30_000

export default function AdminPage() {
  const [sources, setSources] = useState([])
  const [metrics, setMetrics] = useState(null)
  const [reviewItems, setReviewItems] = useState([])
  const [sourcesLoading, setSourcesLoading] = useState(true)
  const [metricsLoading, setMetricsLoading] = useState(true)
  const [reviewLoading, setReviewLoading] = useState(true)
  const [sourcesError, setSourcesError] = useState(null)
  const [metricsError, setMetricsError] = useState(null)
  const [reviewError, setReviewError] = useState(null)
  const [refreshingSource, setRefreshingSource] = useState(null)
  const [lastUpdated, setLastUpdated] = useState(null)
  const pollRef = useRef(null)

  async function fetchSources() {
    const { data, error } = await getSources()
    if (error) {
      setSourcesError(error)
    } else {
      setSources(data || [])
      setSourcesError(null)
      setLastUpdated(new Date())
    }
    setSourcesLoading(false)
  }

  async function fetchMetrics() {
    const { data, error } = await getMetrics()
    if (error) {
      setMetricsError(error)
    } else {
      setMetrics(data)
      setMetricsError(null)
    }
    setMetricsLoading(false)
  }

  async function fetchReviewQueue() {
    const { data, error } = await getReviewQueue()
    if (error) {
      setReviewError(error)
    } else {
      setReviewItems(data || [])
      setReviewError(null)
    }
    setReviewLoading(false)
  }

  function fetchAll() {
    fetchSources()
    fetchMetrics()
    fetchReviewQueue()
  }

  // Initial load + 30s auto-poll (DP-UI-02)
  useEffect(() => {
    fetchAll()
    pollRef.current = setInterval(fetchAll, POLL_INTERVAL_MS)
    return () => {
      if (pollRef.current) clearInterval(pollRef.current)
    }
  }, [])

  async function handleRefresh(sourceName) {
    setRefreshingSource(sourceName)
    const { error } = await triggerRefresh(sourceName)
    setRefreshingSource(null)
    if (error) {
      setSourcesError(error)
    } else {
      // Re-fetch sources to reflect new status
      await fetchSources()
    }
  }

  async function handleOverride(signalId, label) {
    const { error } = await submitOverride(signalId, { label })
    if (error) {
      setReviewError(error)
    } else {
      // Remove the overridden item from the queue
      setReviewItems((prev) => prev.filter((item) => item.signal_id !== signalId))
    }
  }

  return (
    <div className="max-w-6xl mx-auto px-4 py-6 space-y-8">
      <h1 className="text-xl font-semibold text-gray-800">Admin Dashboard</h1>

      <section>
        <h2 className="text-base font-semibold text-gray-700 mb-3">Pipeline Metrics</h2>
        <MetricsDashboard metrics={metrics} isLoading={metricsLoading} error={metricsError} />
      </section>

      <section>
        <h2 className="text-base font-semibold text-gray-700 mb-3">Data Sources</h2>
        {sourcesLoading ? (
          <div className="text-sm text-gray-500">Loading sources…</div>
        ) : (
          <SourcesTable
            sources={sources}
            refreshingSource={refreshingSource}
            onRefresh={handleRefresh}
            lastUpdated={lastUpdated}
            error={sourcesError}
          />
        )}
      </section>

      <section>
        <h2 className="text-base font-semibold text-gray-700 mb-3">Classification Review Queue</h2>
        {reviewLoading ? (
          <div className="text-sm text-gray-500">Loading review queue…</div>
        ) : (
          <OverrideQueue items={reviewItems} onOverride={handleOverride} error={reviewError} />
        )}
      </section>
    </div>
  )
}
