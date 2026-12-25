import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { authApi } from '@/api/endpoints/phase-one'
import { ApiError, setAccessToken } from '@/api/client'
import { AuthProvider } from './AuthProvider'
import { useSession } from './session-context'
import { memorySession } from './session-memory'
import { releaseCardSessionEvent, type CardSessionEnd } from '@/bridge/card-session-lifecycle'

afterEach(() => { cleanup(); setAccessToken(null); vi.restoreAllMocks() })
beforeEach(() => { vi.spyOn(authApi, 'restore').mockRejectedValue(new ApiError(401, 'AUTH_INVALID', 'No session')) })
function Probe() {
  const session = useSession()
  return <>
    <output>{session.restoring ? 'restoring' : session.signedIn ? 'signed-in' : 'signed-out'}</output>
    {session.restoreError && <button onClick={session.retryRestore}>Retry</button>}
    <button onClick={() => void session.login('demo', 'test-password')}>Login</button>
    <button onClick={() => void session.logout()}>Logout</button>
  </>
}
function show() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(<QueryClientProvider client={client}><AuthProvider><Probe /></AuthProvider></QueryClientProvider>)
}

it('retains an unexpired in-memory login across a provider remount and removes it on logout', async () => {
  vi.spyOn(authApi, 'login').mockResolvedValue({ token: 'hot-session-test', expires_at: Math.floor(Date.now() / 1000) + 3600 })
  const logout = vi.spyOn(authApi, 'logout').mockResolvedValue(new Response(null, { status: 204 }))
  const original = show()
  await screen.findByText('signed-out')
  fireEvent.click(screen.getByText('Login'))
  expect(await screen.findByText('signed-in')).toBeVisible()
  original.unmount()
  show()
  expect(screen.getByText('signed-in')).toBeVisible()
  expect(localStorage.length).toBe(0)
  expect(sessionStorage.length).toBe(0)
  fireEvent.click(screen.getByText('Logout'))
  expect(await screen.findByText('signed-out')).toBeVisible()
  expect(logout).toHaveBeenCalledOnce()
  expect(memorySession.token).toBeNull()
  expect(memorySession.expiresAt).toBe(0)
})

it('does not restore an expired login from hot memory', async () => {
  setAccessToken('expired-test')
  memorySession.expiresAt = Date.now() - 1000
  show()
  expect(await screen.findByText('signed-out')).toBeVisible()
  expect(memorySession.token).toBeNull()
})

it('waits for cookie recovery and keeps the original expiry without browser token storage', async () => {
  let finish!: (value: { token: string; expires_at: number }) => void
  vi.mocked(authApi.restore).mockImplementation(() => new Promise((resolve) => { finish = resolve }))
  show()
  expect(screen.getByText('restoring')).toBeVisible()
  const expiry = Math.floor(Date.now() / 1000) + 1000
  finish({ token: 'restored-test-session', expires_at: expiry })
  expect(await screen.findByText('signed-in')).toBeVisible()
  expect(memorySession.expiresAt).toBe(expiry * 1000)
  expect(localStorage.length).toBe(0)
  expect(sessionStorage.length).toBe(0)
})

it('offers retry when restoration is unavailable and recovers without treating the user as logged out', async () => {
  vi.mocked(authApi.restore).mockRejectedValueOnce(new ApiError(0, 'BACKEND_UNAVAILABLE', 'Offline'))
    .mockResolvedValueOnce({ token: 'retry-test-session', expires_at: Math.floor(Date.now() / 1000) + 1000 })
  show()
  fireEvent.click(await screen.findByText('Retry'))
  expect(await screen.findByText('signed-in')).toBeVisible()
})

it('keeps the card frame mounted until logout release is acknowledged', async () => {
  setAccessToken('logout-test-session')
  memorySession.expiresAt = Date.now() + 60000
  vi.spyOn(authApi, 'logout').mockResolvedValue(new Response(null, { status: 204 }))
  let finish: (() => void) | undefined
  const handler = (event: Event) => {
    const request = (event as CustomEvent<CardSessionEnd>).detail
    request.handled = true
    finish = request.complete
  }
  window.addEventListener(releaseCardSessionEvent, handler)
  try {
    show()
    fireEvent.click(screen.getByText('Logout'))
    await waitFor(() => expect(finish).toBeTypeOf('function'))
    expect(memorySession.token).toBeNull()
    expect(screen.getByText('signed-in')).toBeVisible()
    finish!()
    expect(await screen.findByText('signed-out')).toBeVisible()
  } finally { window.removeEventListener(releaseCardSessionEvent, handler) }
})

it('releases the owned card when the original login expires', async () => {
  setAccessToken('expiring-test-session')
  memorySession.expiresAt = Date.now() + 100
  let finish: (() => void) | undefined
  const handler = (event: Event) => {
    const request = (event as CustomEvent<CardSessionEnd>).detail
    request.handled = true
    finish = request.complete
  }
  window.addEventListener(releaseCardSessionEvent, handler)
  try {
    show()
    await waitFor(() => expect(finish).toBeTypeOf('function'))
    expect(memorySession.token).toBeNull()
    finish!()
    expect(await screen.findByText('signed-out')).toBeVisible()
  } finally { window.removeEventListener(releaseCardSessionEvent, handler) }
})
