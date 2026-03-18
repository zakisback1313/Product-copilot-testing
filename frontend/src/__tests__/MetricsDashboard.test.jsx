import React from 'react'
import { render, screen } from '@testing-library/react'
import { describe, it, expect } from 'vitest'
import MetricsDashboard, { enrichmentRateColour } from '../components/Admin/MetricsDashboard.jsx'

const baseMetrics = {
  total_signals: 500,
  total_documents: 1200,
  enrichment_rate: 0.85,
  vector_count: 980,
  avg_pipeline_duration_sec: 42,
  failed_source_count: 0,
  last_ingestion_run_at: new Date().toISOString(),
}

describe('MetricsDashboard — enrichmentRateColour', () => {
  it('returns green classes for rate >= 80%', () => {
    const { bg, text } = enrichmentRateColour(80)
    expect(bg).toContain('green')
    expect(text).toContain('green')
  })

  it('returns yellow classes for rate 60–79%', () => {
    const { bg, text } = enrichmentRateColour(70)
    expect(bg).toContain('yellow')
    expect(text).toContain('yellow')
  })

  it('returns red classes for rate < 60%', () => {
    const { bg, text } = enrichmentRateColour(59)
    expect(bg).toContain('red')
    expect(text).toContain('red')
  })
})

describe('MetricsDashboard — rendering', () => {
  it('renders metrics dashboard', () => {
    render(<MetricsDashboard metrics={baseMetrics} isLoading={false} error={null} />)
    expect(screen.getByTestId('metrics-dashboard')).toBeInTheDocument()
  })

  it('stale metrics banner shown when last_ingestion_run_at > 25h ago', () => {
    const staleDate = new Date(Date.now() - 26 * 60 * 60 * 1000).toISOString()
    const staleMetrics = { ...baseMetrics, last_ingestion_run_at: staleDate }
    render(<MetricsDashboard metrics={staleMetrics} isLoading={false} error={null} />)
    expect(screen.getByTestId('metrics-stale-banner')).toBeInTheDocument()
  })

  it('no stale banner when last_ingestion_run_at is recent', () => {
    render(<MetricsDashboard metrics={baseMetrics} isLoading={false} error={null} />)
    expect(screen.queryByTestId('metrics-stale-banner')).not.toBeInTheDocument()
  })

  it('shows loading skeleton when isLoading=true', () => {
    const { container } = render(<MetricsDashboard metrics={null} isLoading={true} error={null} />)
    expect(screen.getByTestId('metrics-dashboard')).toBeInTheDocument()
    expect(container.querySelectorAll('.animate-pulse').length).toBeGreaterThan(0)
  })
})
