import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { setAccessToken } from '@/api/client'
import { CardConnectionProvider } from './CardConnectionProvider'
import { useCardConnection } from './card-connection-context'
import { releaseCardSession } from './card-session-lifecycle'

vi.mock('@/config/features', () => ({ isMockMode: false }))
afterEach(() => { cleanup(); setAccessToken(null); vi.unstubAllEnvs() })

function Probe({ page = 'card' }: { page?: string }) {
  const { connection, updateConnection, disconnect } = useCardConnection()
  return <>
    <p>{page}</p><output aria-label="Connection">{JSON.stringify(connection ?? null)}</output>
    <button onClick={() => updateConnection({ status: 'card_connected', card_id: 'owned-card', owner_user_id: 'owner', receipt_count: 4 })}>Connect test card</button>
    <button onClick={() => updateConnection({ status: 'completed', card_id: 'owned-card', receipt_count: 0 })}>Complete operation</button>
    <button onClick={() => updateConnection({ status: 'cancelled' })}>Disconnect test card</button>
    <button onClick={disconnect}>Request disconnect</button>
  </>
}

it('preserves connection across page changes and completion, clears it on disconnect', () => {
  const { rerender } = render(<CardConnectionProvider enabled={false}><Probe /></CardConnectionProvider>)
  fireEvent.click(screen.getByText('Connect test card'))
  expect(screen.getByLabelText('Connection')).toHaveTextContent('owned-card')
  rerender(<CardConnectionProvider enabled={false}><Probe page="pin" /></CardConnectionProvider>)
  expect(screen.getByLabelText('Connection')).toHaveTextContent('owned-card')
  fireEvent.click(screen.getByText('Complete operation'))
  expect(screen.getByLabelText('Connection')).toHaveTextContent('"status":"card_connected"')
  expect(screen.getByLabelText('Connection')).toHaveTextContent('"receipt_count":0')
  fireEvent.click(screen.getByText('Disconnect test card'))
  expect(screen.getByLabelText('Connection')).toHaveTextContent('null')
})

it('keeps the frame across navigation, releases explicitly, and validates message boundaries', async () => {
  const origin = 'http://127.0.0.1:8766'
  vi.stubEnv('VITE_BRIDGE_ORIGIN', origin)
  setAccessToken('test-token-memory-only')
  const { rerender, unmount } = render(<CardConnectionProvider enabled><Probe /></CardConnectionProvider>)
  const frame = screen.getByTitle('Phiên kết nối thẻ') as HTMLIFrameElement
  const op = new URL(frame.src).searchParams.get('op')
  const send = vi.spyOn(frame.contentWindow!, 'postMessage').mockImplementation(() => undefined)
  const ready = { type: 'releasepass.card-session', version: 1, flow: 'session', operation_id: op, kind: 'ready' }
  const post = (data: unknown, from = origin, source = frame.contentWindow) => act(() => {
    window.dispatchEvent(new MessageEvent('message', { origin: from, source, data }))
  })
  post(ready, 'https://invalid.example')
  post(ready, origin, window)
  post({ ...ready, operation_id: 'wrong' })
  expect(send).not.toHaveBeenCalled()
  post(ready)
  expect(send).toHaveBeenCalledWith(expect.objectContaining({ type: 'releasepass.bridge.authorize', token: 'test-token-memory-only' }), origin)
  post({ ...ready, kind: 'snapshot', connected: true, card_id: 'owned-card', owner_user_id: 'owner' })
  rerender(<CardConnectionProvider enabled><Probe page="other-route" /></CardConnectionProvider>)
  expect(screen.getByTitle('Phiên kết nối thẻ')).toBe(frame)
  expect(screen.getByLabelText('Connection')).toHaveTextContent('owned-card')
  expect(send).not.toHaveBeenCalledWith(expect.objectContaining({ type: 'releasepass.card-session.release' }), origin)
  fireEvent.click(screen.getByText('Request disconnect'))
  expect(send).toHaveBeenCalledWith(expect.objectContaining({ type: 'releasepass.card-session.disconnect' }), origin)
  expect(screen.getByLabelText('Connection')).toHaveTextContent('owned-card')
  post({ ...ready, kind: 'snapshot', connected: false })
  expect(screen.getByLabelText('Connection')).toHaveTextContent('null')
  const released = releaseCardSession()
  expect(send).toHaveBeenCalledWith(expect.objectContaining({ type: 'releasepass.card-session.release' }), origin)
  post({ ...ready, kind: 'released' })
  await released
  send.mockClear()
  unmount()
  expect(send).not.toHaveBeenCalledWith(expect.objectContaining({ type: 'releasepass.card-session.release' }), origin)
})
