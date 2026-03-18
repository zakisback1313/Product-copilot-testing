import React from 'react'
import { render, screen } from '@testing-library/react'
import { describe, it, expect, vi } from 'vitest'
import SourcesTable from '../components/Admin/SourcesTable.jsx'

const healthySources = [
  {
    source_name: 'JIRA_JSD',
    status: 'SUCCESS',
    last_run_at: new Date().toISOString(),
    record_count: 120,
    freshness_hours: 2,
    error_message: null,
  },
]

const mixedSources = [
  {
    source_name: 'JIRA_JSD',
    status: 'SUCCESS',
    last_run_at: new Date().toISOString(),
    record_count: 120,
    freshness_hours: 2,
    error_message: null,
  },
  {
    source_name: 'SALESFORCE',
    status: 'FAILED',
    last_run_at: new Date().toISOString(),
    record_count: 0,
    freshness_hours: 48,
    error_message: 'Auth token expired',
  },
]

describe('SourcesTable', () => {
  it('FAILED source row has red styling', () => {
    render(
      <SourcesTable
        sources={mixedSources}
        refreshingSource={null}
        onRefresh={() => {}}
        lastUpdated={new Date()}
        error={null}
      />,
    )
    const failedRow = screen.getByTestId('sources-table-row-SALESFORCE')
    expect(failedRow.className).toContain('bg-red-50')
  })

  it('all-healthy banner shown when no FAILED sources', () => {
    render(
      <SourcesTable
        sources={healthySources}
        refreshingSource={null}
        onRefresh={() => {}}
        lastUpdated={new Date()}
        error={null}
      />,
    )
    expect(screen.getByTestId('sources-all-healthy-banner')).toBeInTheDocument()
  })

  it('all-healthy banner not shown when a source is FAILED', () => {
    render(
      <SourcesTable
        sources={mixedSources}
        refreshingSource={null}
        onRefresh={() => {}}
        lastUpdated={new Date()}
        error={null}
      />,
    )
    expect(screen.queryByTestId('sources-all-healthy-banner')).not.toBeInTheDocument()
  })

  it('refresh button is disabled when source is running', () => {
    render(
      <SourcesTable
        sources={healthySources}
        refreshingSource="JIRA_JSD"
        onRefresh={() => {}}
        lastUpdated={new Date()}
        error={null}
      />,
    )
    expect(screen.getByTestId('refresh-button-JIRA_JSD')).toBeDisabled()
  })

  it('last-updated timestamp is displayed', () => {
    const ts = new Date()
    render(
      <SourcesTable
        sources={healthySources}
        refreshingSource={null}
        onRefresh={() => {}}
        lastUpdated={ts}
        error={null}
      />,
    )
    expect(screen.getByTestId('sources-last-updated')).toBeInTheDocument()
  })
})
