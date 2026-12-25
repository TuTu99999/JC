import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, expect, it, vi } from 'vitest'
import type { AdminOverview } from '@/types/admin'
import { AdminDashboard } from './AdminDashboard'

const empty: AdminOverview = {
  pending_unlock: 0, unlock_requests: [],
  users: 3, active_users: 3, projects: 1, active_cards: 1, warning_cards: 0, pin_warnings: 0, key_warnings: 0,
  pending_recovery: 0, recovery_requests: [], without_role: { count: 0, usernames: [] },
  without_card: { count: 0, usernames: [] }, self_issued: [], deployments: [],
  warning_before: 0, checked_at: 1_800_000_000, recent_activity: [],
}
const state = vi.hoisted(() => ({ data: undefined as unknown }))
vi.mock('@/api/endpoints/admin', () => ({ adminApi: { overview: vi.fn(async () => state.data) } }))
vi.mock('@/api/endpoints/cards', () => ({ cardsApi: { photo: vi.fn(async () => new Blob(['x'], { type: 'image/png' })) } }))
afterEach(cleanup)

const show = (data: AdminOverview) => {
  state.data = data
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <MemoryRouter><AdminDashboard /></MemoryRouter></QueryClientProvider>)
}

it('says there is nothing to do when every work list is empty', async () => {
  show(empty)
  expect(await screen.findByText('Chưa có việc cần xử lý.')).toBeVisible()
  expect(screen.getByText('Chưa có thẻ cấp gần đây.')).toBeVisible()
})

it('links each work item to the exact place an Admin acts on it', async () => {
  show({ ...empty,
    pending_recovery: 1, recovery_requests: [{ id: 'r1', card_id: 'RP-2026A-0009', owner_username: 'tu', created_at: 1_800_000_000 }],
    without_role: { count: 7, usernames: ['a', 'b', 'c', 'd', 'e'] },
    without_card: { count: 1, usernames: ['newbie'] },
    deployments: [{ project_id: 'p1', project_name: 'Demo', unknown: 2, started: 1 }],
    self_issued: [{ card_id: 'RP-2026A-0010', owner_username: 'newbie', display_name: 'Phạm Tú', employee_code: 'NV-1', has_photo: false, issued_at: 1_800_000_000 }],
    recent_activity: [
      { id: 1, action: 'card.revoke', actor: 'x', actor_username: 'admin', entity_type: 'card', entity_id: 'c', created_at: 1_800_000_000 },
      { id: 2, action: 'oracle.enrollment.complete', actor: 'y', actor_username: 'newbie', entity_type: 'card', entity_id: 'c', created_at: 1_800_000_000 },
      { id: 3, action: 'brand.new', actor: 'z', actor_username: 'admin', entity_type: 'x', entity_id: 'x', created_at: 1_800_000_000 },
    ] })
  const work = await screen.findByRole('region', { name: 'Việc cần xử lý' })
  expect(within(work).getByRole('link', { name: 'Xem yêu cầu · Khôi phục PIN' })).toHaveAttribute('href', '/admin/cards?card=RP-2026A-0009&tab=recovery')
  expect(within(work).getByText('7 tài khoản')).toBeVisible()
  expect(within(work).getByRole('link', { name: 'Phân vai trò · Chưa phân vai trò' })).toHaveAttribute('href', '/admin/projects')
  expect(within(work).getByRole('link', { name: 'Xem tài khoản · Chưa tạo thẻ' })).toHaveAttribute('href', '/admin/users')
  expect(within(work).getByRole('link', { name: 'Xem triển khai · Triển khai chưa rõ kết quả' })).toHaveAttribute('href', '/deployments?project=p1&status=UNKNOWN')
  expect(within(work).getByRole('link', { name: 'Xem triển khai · Triển khai đang chạy' })).toHaveAttribute('href', '/deployments?project=p1&status=STARTED')
  const issued = screen.getByRole('region', { name: 'Thẻ cấp gần đây' })
  expect(within(issued).getByText('Phạm Tú')).toBeVisible()
  expect(within(issued).getByText('NV-1')).toBeVisible()
  expect(within(issued).getByRole('link', { name: 'Xem hồ sơ Phạm Tú' })).toHaveAttribute('href', '/admin/cards?card=RP-2026A-0010&tab=profile')
  const activity = screen.getByRole('region', { name: 'Hoạt động gần đây' })
  const items = within(activity).getAllByRole('listitem')
  expect(items[0]).toHaveTextContent('Thu hồi thẻ')
  expect(within(items[0]).getByLabelText('Bảo mật')).toBeInTheDocument()
  expect(items[1]).toHaveTextContent('Hoàn tất cấp thẻ')
  expect(items[1]).toHaveTextContent('newbie')
  expect(within(items[1]).queryByLabelText('Bảo mật')).not.toBeInTheDocument()
  expect(items[2]).toHaveTextContent('brand.new')
})

it('uses API counts including zero and places them before work, with navigable metrics', async () => {
  show({ ...empty, users: 42, active_users: 36, projects: 7, active_cards: 19 })
  const figures = await screen.findByRole('region', { name: 'Số liệu hệ thống' })
  for (const [label, value, to] of [['Tài khoản', '42', '/admin/users'], ['Dự án', '7', '/admin/projects'],
    ['Thẻ hoạt động', '19', '/admin/cards'], ['Thẻ cần kiểm tra', '0', '/admin/cards']]) {
    const link = within(figures).getByRole('link', { name: new RegExp(label) })
    expect(link).toHaveAttribute('href', to)
    expect(within(link).getByText(value)).toBeVisible()
  }
  expect(within(figures).getByText('36 hoạt động')).toBeVisible()
  expect(figures.compareDocumentPosition(screen.getByRole('region', { name: 'Việc cần xử lý' })) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
})

it('shows running deployments without incorrectly claiming there is nothing to handle', async () => {
  show({ ...empty, deployments: [{ project_id: 'p2', project_name: 'Second', unknown: 0, started: 1 }] })
  expect(await screen.findByText('Triển khai đang chạy')).toBeVisible()
  expect(screen.queryByText('Chưa có việc cần xử lý.')).not.toBeInTheDocument()
})

it('keeps every listed recovery reachable and all warning actions visible', async () => {
  show({ ...empty, pending_recovery: 2, warning_cards: 1, pin_warnings: 1, key_warnings: 1,
    recovery_requests: ['c1', 'c2'].map((id) => ({ id, card_id: id, owner_username: `owner-${id}`, created_at: 1_800_000_000 })) })
  const work = await screen.findByRole('region', { name: 'Việc cần xử lý' })
  for (const id of ['c1', 'c2']) expect(within(work).getByRole('link', { name: `owner-${id}` })).toHaveAttribute('href', `/admin/cards?card=${id}&tab=recovery`)
  expect(within(work).getByRole('link', { name: 'Xem thẻ · PIN sắp hoặc đã hết hạn' })).toHaveAttribute('href', '/admin/cards')
  expect(within(work).getByRole('link', { name: 'Xem thẻ · Khóa ký cần kiểm tra' })).toHaveAttribute('href', '/admin/cards')
})

it('limits the feed to five meaningful events while retaining security failures', async () => {
  show({ ...empty, recent_activity: ['auth.login', 'auth.logout', 'auth.login_failed', ...Array<string>(7).fill('project.create')].map((action, id) => ({
    id, action, actor: 'x', actor_username: 'actual-user', entity_type: 'user', entity_id: 'u1', created_at: 1_799_999_880,
  })) })
  const activity = await screen.findByRole('region', { name: 'Hoạt động gần đây' })
  expect(within(activity).getAllByRole('listitem')).toHaveLength(5)
  expect(within(activity).getByText('Đăng nhập thất bại')).toBeVisible()
  expect(within(activity).queryByText('Đăng nhập', { exact: true })).not.toBeInTheDocument()
  expect(within(activity).queryByText('Đăng xuất', { exact: true })).not.toBeInTheDocument()
  expect(within(activity).getByRole('link', { name: 'Xem nhật ký' })).toHaveAttribute('href', '/admin/audit')
})
