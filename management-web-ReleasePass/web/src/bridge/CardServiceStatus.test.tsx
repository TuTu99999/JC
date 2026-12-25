import { act, cleanup, render, screen } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { CardServiceStatus } from './CardServiceStatus'
import { setAccessToken } from '@/api/client'

afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllEnvs(); setAccessToken(null) })
const origin = 'http://127.0.0.1:8766'

it('observes only the trusted frame and never creates a PIN input or card action', () => {
  vi.stubEnv('VITE_BRIDGE_ORIGIN', origin)
  setAccessToken('only-in-memory')
  const { container, unmount } = render(<CardServiceStatus backend="online" />)
  const frame = screen.getByTitle('Trạng thái dịch vụ thẻ') as HTMLIFrameElement
  const id = new URL(frame.src).searchParams.get('op')
  const data = { type: 'releasepass.card-service', version: 1, flow: 'status', operation_id: id }
  const send = vi.spyOn(frame.contentWindow!, 'postMessage')
  const post = (extra: object, from = origin, source = frame.contentWindow) => act(() => {
    window.dispatchEvent(new MessageEvent('message', { origin: from, source, data: { ...data, ...extra } }))
  })
  post({ kind: 'ready' }, 'https://untrusted.invalid')
  post({ kind: 'ready' }, origin, window)
  post({ kind: 'ready', operation_id: 'other' })
  expect(send).not.toHaveBeenCalled()
  post({ kind: 'ready' })
  expect(send).toHaveBeenCalledWith({ type: 'releasepass.bridge.authorize', version: 1, flow: 'status', operation_id: id, token: 'only-in-memory' }, origin)
  post({ kind: 'snapshot', bridge: 'online', reader: 'connected', reader_name: 'Oracle reader' })
  expect(screen.getByText('Đã kết nối')).toBeInTheDocument()
  post({ kind: 'snapshot', bridge: 'online', reader: 'missing' }, 'https://untrusted.invalid')
  expect(screen.queryByText('Không tìm thấy')).toBeNull()
  post({ kind: 'snapshot', bridge: 'online', reader: 'available' })
  expect(screen.getByText('Đã nhận diện')).toBeInTheDocument()
  post({ kind: 'snapshot', bridge: 'offline', reader: 'unknown' })
  expect(screen.getByText('Mất kết nối')).toBeInTheDocument()
  expect(container.querySelector('input')).toBeNull()
  expect(frame.src).not.toContain('only-in-memory')
  send.mockClear()
  unmount()
  expect(send).not.toHaveBeenCalled() // an observer must not release the operation frame's card
})

it('marks an unresponsive bridge offline and rejects remote configuration', () => {
  vi.useFakeTimers()
  vi.stubEnv('VITE_BRIDGE_ORIGIN', 'https://untrusted.invalid')
  render(<CardServiceStatus backend="online" />)
  expect(screen.queryByTitle('Trạng thái dịch vụ thẻ')).toBeNull()
  act(() => vi.advanceTimersByTime(22_000))
  expect(screen.getByText('Mất kết nối')).toBeInTheDocument()
})
