import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { submitQuery, getSources, triggerRefresh } from '../api.js'

// Mock global fetch
const mockFetch = vi.fn()
globalThis.fetch = mockFetch

beforeEach(() => {
  mockFetch.mockReset()
})

afterEach(() => {
  vi.restoreAllMocks()
})

function makeResponse(status, body) {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
    text: async () => JSON.stringify(body),
  }
}

describe('submitQuery', () => {
  it('returns data on 200', async () => {
    const responseBody = { response_text: 'Test answer', citations: [], freshness_warnings: [] }
    mockFetch.mockResolvedValueOnce(makeResponse(200, responseBody))
    const { data, error } = await submitQuery({ query: 'test' })
    expect(error).toBeNull()
    expect(data.response_text).toBe('Test answer')
  })

  it('returns error string on non-2xx', async () => {
    mockFetch.mockResolvedValueOnce(makeResponse(500, { detail: 'Internal error' }))
    const { data, error } = await submitQuery({ query: 'test' })
    expect(data).toBeNull()
    expect(typeof error).toBe('string')
    expect(error).toContain('500')
  })
})

describe('getSources', () => {
  it('returns array on 200', async () => {
    const sources = [{ source_name: 'JIRA_JSD', status: 'SUCCESS' }]
    mockFetch.mockResolvedValueOnce(makeResponse(200, sources))
    const { data, error } = await getSources()
    expect(error).toBeNull()
    expect(Array.isArray(data)).toBe(true)
    expect(data[0].source_name).toBe('JIRA_JSD')
  })

  it('returns error string on non-2xx', async () => {
    mockFetch.mockResolvedValueOnce(makeResponse(503, {}))
    const { data, error } = await getSources()
    expect(data).toBeNull()
    expect(typeof error).toBe('string')
  })
})

describe('triggerRefresh', () => {
  it('returns result on 202', async () => {
    const result = { status: 'triggered', source_name: 'JIRA_JSD' }
    mockFetch.mockResolvedValueOnce(makeResponse(202, result))
    const { data, error } = await triggerRefresh('JIRA_JSD')
    expect(error).toBeNull()
    expect(data.status).toBe('triggered')
  })

  it('handles 429 rate limit with descriptive error', async () => {
    mockFetch.mockResolvedValueOnce({ ok: false, status: 429, json: async () => ({}), text: async () => '' })
    const { data, error } = await triggerRefresh('JIRA_JSD')
    expect(data).toBeNull()
    expect(error).toContain('Rate limit')
  })
})
