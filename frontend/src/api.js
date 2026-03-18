const BASE_URL = import.meta.env.VITE_API_BASE_URL || ''

/**
 * Wraps fetch with an AbortController timeout (DP-UI-03).
 * @param {string} url
 * @param {RequestInit} options
 * @param {number} timeoutMs
 * @returns {Promise<Response>}
 */
async function fetchWithTimeout(url, options = {}, timeoutMs = 35000) {
  const controller = new AbortController()
  const timerId = setTimeout(() => controller.abort(), timeoutMs)
  try {
    const response = await fetch(url, { ...options, signal: controller.signal })
    return response
  } finally {
    clearTimeout(timerId)
  }
}

/**
 * Extracts a safe, human-readable error string from a response or caught error (DP-UI-06).
 * Never propagates raw error objects.
 * @param {unknown} err
 * @returns {string}
 */
function extractErrorMessage(err) {
  if (err instanceof DOMException && err.name === 'AbortError') {
    return 'Request timed out. Please try again.'
  }
  if (err instanceof Error) {
    return err.message || 'An unexpected error occurred.'
  }
  return 'An unexpected error occurred.'
}

/**
 * POST /query/
 * @param {{ query: string }} payload
 * @returns {Promise<{ data: object|null, error: string|null }>}
 */
export async function submitQuery(payload) {
  try {
    const response = await fetchWithTimeout(`${BASE_URL}/query/`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    })
    if (!response.ok) {
      const text = await response.text().catch(() => '')
      return { data: null, error: `Server error (${response.status}). Please try again.` }
    }
    const data = await response.json()
    return { data, error: null }
  } catch (err) {
    return { data: null, error: extractErrorMessage(err) }
  }
}

/**
 * GET /admin/sources
 * @returns {Promise<{ data: object[]|null, error: string|null }>}
 */
export async function getSources() {
  try {
    const response = await fetchWithTimeout(`${BASE_URL}/admin/sources`)
    if (!response.ok) {
      return { data: null, error: `Failed to load sources (${response.status}).` }
    }
    const data = await response.json()
    return { data, error: null }
  } catch (err) {
    return { data: null, error: extractErrorMessage(err) }
  }
}

/**
 * GET /admin/metrics
 * @returns {Promise<{ data: object|null, error: string|null }>}
 */
export async function getMetrics() {
  try {
    const response = await fetchWithTimeout(`${BASE_URL}/admin/metrics`)
    if (!response.ok) {
      return { data: null, error: `Failed to load metrics (${response.status}).` }
    }
    const data = await response.json()
    return { data, error: null }
  } catch (err) {
    return { data: null, error: extractErrorMessage(err) }
  }
}

/**
 * POST /admin/sources/{name}/refresh
 * @param {string} sourceName
 * @returns {Promise<{ data: object|null, error: string|null }>}
 */
export async function triggerRefresh(sourceName) {
  try {
    const response = await fetchWithTimeout(
      `${BASE_URL}/admin/sources/${encodeURIComponent(sourceName)}/refresh`,
      { method: 'POST' },
    )
    if (response.status === 429) {
      return { data: null, error: 'Rate limit: this source was refreshed recently. Please wait before trying again.' }
    }
    if (!response.ok) {
      return { data: null, error: `Refresh failed (${response.status}).` }
    }
    const data = await response.json()
    return { data, error: null }
  } catch (err) {
    return { data: null, error: extractErrorMessage(err) }
  }
}

/**
 * GET /admin/review-queue
 * @returns {Promise<{ data: object[]|null, error: string|null }>}
 */
export async function getReviewQueue() {
  try {
    const response = await fetchWithTimeout(`${BASE_URL}/admin/review-queue`)
    if (!response.ok) {
      return { data: null, error: `Failed to load review queue (${response.status}).` }
    }
    const data = await response.json()
    return { data, error: null }
  } catch (err) {
    return { data: null, error: extractErrorMessage(err) }
  }
}

/**
 * POST /admin/signals/{id}/override
 * @param {string|number} signalId
 * @param {{ label: string }} payload
 * @returns {Promise<{ data: object|null, error: string|null }>}
 */
export async function submitOverride(signalId, payload) {
  try {
    const response = await fetchWithTimeout(
      `${BASE_URL}/admin/signals/${encodeURIComponent(signalId)}/override`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      },
    )
    if (response.status === 204) {
      return { data: {}, error: null }
    }
    if (!response.ok) {
      return { data: null, error: `Override failed (${response.status}).` }
    }
    const data = await response.json()
    return { data, error: null }
  } catch (err) {
    return { data: null, error: extractErrorMessage(err) }
  }
}
