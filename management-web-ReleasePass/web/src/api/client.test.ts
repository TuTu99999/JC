import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApiError, apiJson, apiRequest, observeApiErrors, setAccessToken } from './client'
import { getErrorGuidance } from './errors'

afterEach(() => {
  setAccessToken(null)
  vi.unstubAllGlobals()
  vi.useRealTimers()
})

it('sends cookies only for explicit browser session endpoints', async () => {
  const transport = vi.fn().mockResolvedValue(Response.json({ token: 'test', expires_at: 1 }))
  await apiRequest('/auth/session', { method: 'POST', authenticated: false, browserSession: true, transport })
  const init = transport.mock.calls[0][1]
  expect(init.credentials).toBe('same-origin')
  expect(init.headers.get('X-ReleasePass-Browser')).toBe('1')
  expect(init.headers.has('Authorization')).toBe(false)
  await expect(apiRequest('/projects', { browserSession: true, transport })).rejects.toThrow('Unexpected browser session path')
  expect(transport).toHaveBeenCalledTimes(1)
})

describe('API client', () => {
  it('sets Bearer and JSON headers from memory for same-origin API requests', async () => {
    const fetchMock = vi.fn().mockResolvedValue(Response.json({ status: 'ok' }))
    vi.stubGlobal('fetch', fetchMock)
    setAccessToken('mock-session')
    await expect(apiJson('/health', { method: 'POST', json: { name: 'demo' } })).resolves.toEqual({ status: 'ok' })
    const [path, init] = fetchMock.mock.calls[0]
    expect(path).toBe('/api/health')
    expect(init.headers.get('Authorization')).toBe('Bearer mock-session')
    expect(init.headers.get('Content-Type')).toBe('application/json')
    expect(init.credentials).toBe('omit')
    expect(init.body).toBe('{"name":"demo"}')
  })

  it('omits Bearer on public requests and rejects paths outside the API', async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(null, { status: 204 }))
    vi.stubGlobal('fetch', fetchMock)
    setAccessToken('mock-session')
    await apiRequest('/auth/login', { authenticated: false })
    expect(fetchMock.mock.calls[0][1].headers.get('Authorization')).toBeNull()
    await expect(apiRequest('/../auth')).rejects.toThrow(TypeError)
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it('retains field errors, correlation ID, and Retry-After', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(Response.json({
      error: { code: 'VALIDATION_ERROR', message: 'Invalid', field_errors: [{ field: 'reason', message: 'Required' }] },
    }, { status: 422, headers: { 'X-Correlation-ID': 'trace-1', 'Retry-After': '60' } })))
    const request = apiRequest('/example')
    await expect(request).rejects.toBeInstanceOf(ApiError)
    await expect(request).rejects.toMatchObject({
      status: 422, code: 'VALIDATION_ERROR', message: 'Invalid', correlationId: 'trace-1',
      retryAfter: 60, fieldErrors: [{ field: 'reason', message: 'Required' }],
    })
  })

  it('normalizes network failures and non-JSON gateway responses', async () => {
    vi.stubGlobal('fetch', vi.fn()
      .mockRejectedValueOnce(new TypeError('Failed to fetch'))
      .mockResolvedValueOnce(new Response('Bad gateway', { status: 502 })))
    await expect(apiRequest('/health')).rejects.toMatchObject({ status: 0, code: 'BACKEND_UNAVAILABLE' })
    await expect(apiRequest('/health')).rejects.toMatchObject({ status: 502, code: 'BACKEND_UNAVAILABLE' })
  })

  it('maps known and unknown codes to Vietnamese guidance', () => {
    expect(getErrorGuidance('VERSION_CONFLICT').action).toContain('Tải lại')
    expect(getErrorGuidance('constructor')).toEqual(getErrorGuidance('HTTP_ERROR'))
  })
})

it('notifies the session only for a 401 sent with its current Bearer token', async () => {
  const observer = vi.fn()
  const stop = observeApiErrors(observer)
  vi.stubGlobal('fetch', vi.fn(() => Promise.resolve(new Response(null, { status: 401 }))))
  setAccessToken('first-session')
  const stale = apiRequest('/me')
  setAccessToken('next-session')
  try {
    await expect(stale).rejects.toMatchObject({ status: 401 })
    await expect(apiRequest('/me')).rejects.toMatchObject({ status: 401 })
    await expect(apiRequest('/auth/login', { authenticated: false })).rejects.toMatchObject({ status: 401 })
    expect(observer.mock.calls.map(([, active]) => active)).toEqual([false, true, false])
  } finally {
    stop()
  }
})

it('blocks writes during maintenance, allows reads, and releases the block after Retry-After', async () => {
  vi.useFakeTimers()
  const fetchMock = vi.fn()
    .mockResolvedValueOnce(Response.json({ error: { code: 'BACKUP_IN_PROGRESS' } }, {
      status: 503, headers: { 'Retry-After': '20' },
    }))
    .mockImplementation(() => Promise.resolve(new Response(null, { status: 204 })))
  vi.stubGlobal('fetch', fetchMock)
  await expect(apiRequest('/auth/login', { method: 'POST' })).rejects.toMatchObject({ status: 503 })
  await expect(apiRequest('/projects', { method: 'POST' })).rejects.toMatchObject({ status: 503 })
  await apiRequest('/projects')
  await apiRequest('/auth/logout', { method: 'POST' })
  expect(fetchMock).toHaveBeenCalledTimes(3)
  vi.setSystemTime(Date.now() + 20001)
  await apiRequest('/projects', { method: 'POST' })
  expect(fetchMock).toHaveBeenCalledTimes(4)
})
