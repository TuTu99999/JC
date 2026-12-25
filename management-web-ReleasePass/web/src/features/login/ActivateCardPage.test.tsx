import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, expect, it, vi } from 'vitest'
import { accounts } from '@/mocks/seed'
import { ActivateCardPage } from './ActivateCardPage'

const state = vi.hoisted(() => ({ activated: false, cardId: 'RP-2026A-0001' as string | null, calls: [] as string[], staged: [] as unknown[] }))
vi.mock('@/api/client', () => ({ apiJson: vi.fn(async (path: string) => {
  state.calls.push(path)
  if (path === '/me') return { memberships: [{ project_id: 'p', role: 'APPROVER' }], card_activation_required: !state.activated, activation_card_id: state.cardId }
  return { items: [], unread_count: 0, has_more: false }
}) }))
vi.mock('@/api/endpoints/cards', () => ({ cardsApi: { enroll: vi.fn(async (body: unknown) => { state.staged.push(body); return { id: 'enroll-1' } }) } }))
vi.mock('@/api/endpoints/extended/card-lab', () => ({ cardLabApi: { stage: vi.fn(async (id: string, body: unknown) => { state.staged.push([id, body]) }) } }))
vi.mock('@/auth/session-context', () => ({ useSession: () => ({ logout: vi.fn() }) }))
vi.mock('@/bridge/CardConnectionProvider', () => ({ CardConnectionProvider: ({ children }: { children: React.ReactNode }) => children }))
vi.mock('@/bridge/BridgeFrame', () => ({ BridgeFrame: ({ flow, operationId, reconcile }: { flow: string; operationId: string; reconcile: () => void }) =>
  <button onClick={() => { state.activated = true; reconcile() }}>{flow} {operationId}</button> }))
afterEach(() => { cleanup(); state.activated = false; state.cardId = 'RP-2026A-0001'; state.calls = []; state.staged = [] })

const renderPage = (user: typeof accounts[number]) => {
  const cache = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(<QueryClientProvider client={cache}><MemoryRouter><ActivateCardPage user={user} /></MemoryRouter></QueryClientProvider>)
  return cache
}

it('shows only first-use activation and refetches server state after the card proof', async () => {
  const cache = renderPage({ ...accounts[2], card_activation_required: true, activation_card_id: 'RP-2026A-0001' })
  expect(screen.getByRole('heading', { name: 'Thiết lập PIN của bạn' })).toBeVisible()
  expect(screen.queryByRole('navigation')).not.toBeInTheDocument()
  expect(screen.queryByRole('textbox')).not.toBeInTheDocument()
  const button = await screen.findByRole('button', { name: 'change-pin RP-2026A-0001' })
  await waitFor(() => expect(cache.getQueryData(['me'])).toMatchObject({ card_activation_required: true }))
  fireEvent.click(button)
  await waitFor(() => expect(cache.getQueryData(['me'])).toMatchObject({ card_activation_required: false }))
  expect(state.calls).not.toContain('/projects')
  cache.clear()
})

it('lets a new cardholder fill their profile, then opens the card frame to set their own PIN', async () => {
  state.cardId = null
  const user = { ...accounts[2], card_activation_required: true, activation_card_id: null,
    memberships: [{ project_id: 'p', role: 'APPROVER' }] } as unknown as typeof accounts[number]
  const cache = renderPage(user)
  expect(screen.getByRole('heading', { name: 'Tạo thẻ của bạn' })).toBeVisible()
  fireEvent.click(screen.getByRole('button', { name: 'Tiếp tục đặt PIN' }))
  expect(await screen.findByText('Nhập mã nhân viên.')).toBeVisible()
  expect(state.staged).toEqual([])
  fireEvent.change(screen.getByLabelText('Mã nhân viên'), { target: { value: 'NV-07' } })
  fireEvent.click(screen.getByRole('button', { name: 'Tiếp tục đặt PIN' }))
  const frame = await screen.findByRole('button', { name: 'enroll enroll-1' })
  expect(state.staged[0]).toEqual({ user_id: user.id, pin_validity_days: 90, key_validity_days: 365 })
  expect(state.staged[1]).toEqual(['enroll-1', expect.objectContaining({ employee_code: 'NV-07', photo: null })])
  fireEvent.click(frame)
  await waitFor(() => expect(cache.getQueryData(['me'])).toMatchObject({ card_activation_required: false }))
  cache.clear()
})
