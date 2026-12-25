import { act, cleanup, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { BridgeFrame } from './BridgeFrame'
import { setAccessToken } from '@/api/client'

afterEach(() => {
  cleanup()
  vi.useRealTimers()
  vi.unstubAllEnvs()
  setAccessToken(null)
})

const operationId = 'a492dab6-1427-4b0d-8a9d-4e8100643b39'
const origin = 'http://127.0.0.1:8766'
const message = { type: 'releasepass.bridge', version: 1, flow: 'enroll', operation_id: operationId, status: 'completed' }

function setup() {
  vi.stubEnv('VITE_BRIDGE_ORIGIN', origin)
  const onStatus = vi.fn()
  const reconcile = vi.fn()
  const { container } = render(<BridgeFrame flow="enroll" operationId={operationId} onStatus={onStatus} reconcile={reconcile} />)
  const iframe = screen.getByTitle('Dịch vụ thẻ ReleasePass') as HTMLIFrameElement
  function post(data: unknown, from = origin, source = iframe.contentWindow) {
    act(() => { window.dispatchEvent(new MessageEvent('message', { origin: from, source, data })) })
  }
  return { container, iframe, post, onStatus, reconcile }
}

describe('BridgeFrame', () => {
  it('accepts only navigation intents from the bound frame and never forwards arbitrary payloads', () => {
    vi.stubEnv('VITE_BRIDGE_ORIGIN', origin)
    const onAction = vi.fn()
    render(<BridgeFrame flow="sign" compact operationId={operationId} onStatus={vi.fn()} reconcile={vi.fn()} onAction={onAction} />)
    const frame = screen.getByTitle('Dịch vụ thẻ ReleasePass') as HTMLIFrameElement
    const data = { type: 'releasepass.bridge.action', version: 1, flow: 'sign', operation_id: operationId, action: 'reject', pin: 'never-forward' }
    const post = (value: object, from = origin, source = frame.contentWindow) => act(() => {
      window.dispatchEvent(new MessageEvent('message', { data: value, origin: from, source }))
    })
    post(data, 'https://untrusted.invalid')
    post(data, origin, window)
    post({ ...data, operation_id: 'stale-operation' })
    post({ ...data, flow: 'enroll' })
    post({ ...data, action: 'submit-pin' })
    expect(onAction).not.toHaveBeenCalled()
    post(data)
    expect(onAction).toHaveBeenLastCalledWith('reject')
    post({ ...data, action: 'back' })
    expect(onAction).toHaveBeenLastCalledWith('back')
    expect(onAction).toHaveBeenCalledTimes(2)
  })
  it('uses compact presentation for personal forms without the surrounding technical panel', () => {
    vi.stubEnv('VITE_BRIDGE_ORIGIN', origin)
    render(<BridgeFrame flow="connect" compact operationId={operationId} onStatus={vi.fn()} reconcile={vi.fn()} />)
    const frame = screen.getByTitle('Dịch vụ thẻ ReleasePass')
    expect(frame.getAttribute('src')).toContain('presentation=compact')
    expect(frame).toHaveClass('border-0')
  })
  it('keeps the connection command frame hidden so the page owns the only connection control', () => {
    vi.stubEnv('VITE_BRIDGE_ORIGIN', origin)
    render(<BridgeFrame flow="connect" connectionOnly operationId={operationId} onStatus={vi.fn()} reconcile={vi.fn()} />)
    const frame = screen.getByTitle('Dịch vụ thẻ ReleasePass')
    expect(frame).not.toBeVisible()
    expect(frame.getAttribute('src')).toContain('purpose=connection')
    expect(screen.queryByRole('button', { name: 'Kết nối thẻ' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Ngắt kết nối' })).toBeNull()
  })
  it('sends the in-memory session only after the exact trusted frame handshake', () => {
    setAccessToken('test-session-memory-only')
    const { iframe, post } = setup()
    const send = vi.spyOn(iframe.contentWindow!, 'postMessage')
    post({ ...message, status: 'ready' }, 'https://untrusted.invalid')
    post({ ...message, status: 'ready' }, origin, window)
    post({ ...message, operation_id: 'different', status: 'ready' })
    expect(send).not.toHaveBeenCalled()
    post({ ...message, status: 'ready' })
    expect(send).toHaveBeenCalledWith({ type: 'releasepass.bridge.authorize', version: 1,
      flow: 'enroll', operation_id: operationId, token: 'test-session-memory-only' }, origin)
    expect(iframe.src).not.toContain('test-session-memory-only')
    expect(localStorage.length).toBe(0)
    expect(sessionStorage.length).toBe(0)
  })

  it('refuses a configured remote bridge before sending credentials', () => {
    vi.stubEnv('VITE_BRIDGE_ORIGIN', 'https://untrusted.invalid')
    render(<BridgeFrame flow="connect" operationId={operationId} onStatus={vi.fn()} reconcile={vi.fn()} />)
    expect(screen.queryByTitle('Dịch vụ thẻ ReleasePass')).toBeNull()
    expect(screen.getByText('Dịch vụ thẻ offline')).toBeVisible()
  })
  it('validates origin, source, type, version, flow and operation before reconciling once', () => {
    const { post, onStatus, reconcile } = setup()
    post(message, 'https://other.invalid')
    post(message, origin, window)
    post({ ...message, type: 'other.bridge' })
    post({ ...message, version: 2 })
    post({ ...message, operation_id: 'old-operation' })
    post({ ...message, flow: 'sign' })
    post({ ...message, status: 'offline' })
    expect(onStatus).not.toHaveBeenCalled()
    expect(reconcile).not.toHaveBeenCalled()

    post({ ...message, status: 'ready' })
    expect(reconcile).not.toHaveBeenCalled()
    post({ ...message, pin: 'private', token: 'private', status: 'unknown' })
    post(message)
    expect(onStatus).toHaveBeenCalledTimes(2)
    expect(onStatus).toHaveBeenLastCalledWith({ status: 'unknown' })
    expect(reconcile).toHaveBeenCalledOnce()
  })

  it('passes only the operation and theme in the URL and renders no React PIN input', () => {
    const { container, iframe, post, reconcile } = setup()
    expect(iframe.getAttribute('src')).toBe(`${origin}/frame/enroll?op=${operationId}&theme=releasepass`)
    expect(iframe.getAttribute('sandbox')).toBe('allow-scripts allow-same-origin')
    expect(container.querySelector('input')).toBeNull()
    post(message)
    expect(reconcile).toHaveBeenCalledOnce()
  })

  it('reports when the bridge does not respond to the handshake', () => {
    vi.useFakeTimers()
    const { onStatus, reconcile } = setup()
    act(() => vi.advanceTimersByTime(8000))
    expect(screen.getByText('Dịch vụ thẻ offline')).toBeVisible()
    expect(onStatus).toHaveBeenCalledWith({ status: 'offline' })
    expect(reconcile).not.toHaveBeenCalled()
  })
})
