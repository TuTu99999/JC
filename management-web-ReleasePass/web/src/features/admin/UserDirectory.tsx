import { useQueries, useQuery, useQueryClient } from '@tanstack/react-query'
import { ChevronLeft, ChevronRight, Plus, Search } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { adminApi } from '@/api/endpoints/admin'
import { canManageAccountState } from '@/auth/permissions'
import { useSession } from '@/auth/session-context'
import { ErrorBanner } from '@/components/ErrorBanner'
import { QueryView, StatusBadge } from '@/components/ReadUI'
import { Button } from '@/components/ui/Button'
import { ConfirmDialog } from '@/components/ui/ConfirmDialog'
import { DataTable } from '@/components/ui/DataTable'
import { InlineFeedback } from '@/components/ui/InlineFeedback'
import { PageHeader } from '@/components/ui/PageHeader'
import { PAGE_SIZE } from '@/lib/pagination'
import type { User } from '@/types/admin'
import type { Me } from '@/types/phase-one'
import { AccountRecoveryDialog } from './AccountRecovery'
import { CreateAccountDialog } from './CreateAccountDialog'
import { directoryPage, userDetailQuery, type DirectoryRole } from './user-directory'
import { UserActions, type UserAction } from './UserActions'
import { useAdminAction } from './useAdminAction'

const roleStyles = {
  Admin: 'bg-teal-50 text-teal-800', Developer: 'bg-blue-50 text-blue-800', Approver: 'bg-violet-50 text-violet-800',
}

export function UserDirectory({ actor }: { actor: Me }) {
  const [search, setSearch] = useSearchParams()
  const [query, setQuery] = useState('')
  const [settledQuery, setSettledQuery] = useState('')
  const [active, setActive] = useState('')
  const [role, setRole] = useState<DirectoryRole>('')
  const [page, setPage] = useState(0)
  const [selection, setSelection] = useState<{ item: User; action: UserAction }>()
  const [notice, setNotice] = useState('')
  const client = useQueryClient()
  const { maintenance } = useSession()
  useEffect(() => { const timer = window.setTimeout(() => setSettledQuery(query.trim()), 250); return () => window.clearTimeout(timer) }, [query])
  const params = new URLSearchParams()
  if (settledQuery) params.set('query', settledQuery)
  if (active === 'archived') params.set('archived', 'true')
  else if (active) params.set('active', active)
  const users = useQuery({ queryKey: ['admin-users', 'directory', params.toString(), role, page],
    queryFn: ({ signal }) => directoryPage(client, params, role, page, signal) })
  useEffect(() => {
    if (users.data?.items.length === 0 && page > 0) setPage((value) => Math.max(0, value - 1))
  }, [users.data, page])

  const refresh = () => {
    for (const key of ['admin-users', 'admin-user', 'admin-overview', 'project-members', 'cards', 'active-card-owners']) {
      void client.invalidateQueries({ queryKey: [key] })
    }
  }
  function choose(item: User, action: UserAction) {
    setNotice('')
    setSelection({ item, action })
  }
  function saved(message: string) { setSelection(undefined); setNotice(message); refresh() }

  return <div className="space-y-6">
    <PageHeader title="Người dùng" action={<Button onClick={() => setSearch({ new: '1' })}><Plus size={19} aria-hidden="true" />Tạo tài khoản</Button>} />
    {search.has('new') && <CreateAccountDialog onClose={() => setSearch({})} onCreated={refresh} />}
    {notice && <InlineFeedback state="success">{notice}</InlineFeedback>}
    <section className="panel space-y-5 [&_tbody_td]:py-4">
      <div className="grid items-center gap-3 lg:grid-cols-[minmax(12rem,1fr)_14rem_14rem]">
        <label className="relative block min-w-0"><span className="sr-only">Tìm theo tên tài khoản</span>
          <Search size={20} aria-hidden="true" className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-text-muted" />
          <input type="search" className="read-select !pl-11" placeholder="Tìm tên tài khoản…" value={query}
            onChange={(event) => { setQuery(event.target.value); setPage(0) }} />
        </label>
        <label><span className="sr-only">Trạng thái</span><select aria-label="Trạng thái" className="read-select" value={active} onChange={(event) => { setActive(event.target.value); setPage(0) }}>
          <option value="">Chưa xóa</option><option value="true">Đang hoạt động</option><option value="false">Đã vô hiệu hóa</option><option value="archived">Đã xóa · giữ lịch sử</option>
        </select></label>
        <label><span className="sr-only">Vai trò</span><select aria-label="Vai trò" className="read-select" value={role} onChange={(event) => { setRole(event.target.value as DirectoryRole); setPage(0) }}>
          <option value="">Tất cả vai trò</option><option value="ADMIN">Admin</option><option value="DEVELOPER">Developer</option><option value="APPROVER">Approver</option>
        </select></label>
      </div>
      <QueryView query={users}>{({ items, hasNext }) => <>
        <DirectoryTable items={items} actor={actor} disabled={!!maintenance} onAction={choose} />
        <DirectoryPagination page={page} count={items.length} hasNext={hasNext} busy={users.isFetching} onChange={setPage} />
      </>}</QueryView>
    </section>
    {selection?.action === 'state' && <UserStateDialog key={selection.item.id} item={selection.item} actor={actor}
      onClose={() => setSelection(undefined)} onSaved={() => saved(`Đã ${selection.item.active ? 'vô hiệu hóa' : 'kích hoạt'} tài khoản ${selection.item.username}.`)} />}
    {selection && selection.action !== 'state' && <AccountRecoveryDialog key={selection.action + selection.item.id}
      mode={selection.action} item={selection.item} onClose={() => setSelection(undefined)} onSaved={() => {
        const archived = selection.action === 'archive'
        if (archived) setPage(0)
        saved(archived ? `Đã xóa tài khoản ${selection.item.username}. Lịch sử được giữ lại.` : `Đã đặt lại mật khẩu cho ${selection.item.username} và thu hồi các phiên đăng nhập cũ.`)
      }} />}
  </div>
}

function DirectoryTable({ items, actor, disabled, onAction }: {
  items: User[]; actor: Me; disabled: boolean; onAction: (item: User, action: UserAction) => void
}) {
  const details = useQueries({ queries: items.map((item) => userDetailQuery(item.id)) })
  const rows = items.map((item, index) => ({ ...item, detail: details[index] }))
  return <div className="[&_th]:text-center [&_td]:text-center [&_dt]:text-center [&_dd]:text-center"><DataTable label="Danh sách tài khoản" rows={rows} rowKey={(item) => item.id} pagination={false}
    emptyMessage="Không có tài khoản phù hợp." columns={[
      { id: 'username', label: 'Tài khoản', render: (item) => <div className="flex min-w-0 items-center justify-center gap-3">
        <span aria-hidden="true" className={`flex size-11 shrink-0 items-center justify-center rounded-full text-sm font-semibold ${item.is_admin ? 'bg-teal-50 text-teal-800' : item.detail.data?.memberships.some(({ role }) => role === 'APPROVER') ? 'bg-violet-50 text-violet-800' : 'bg-blue-50 text-blue-800'}`}>{item.username.slice(0, 2).toLocaleUpperCase('vi')}</span>
        <Link className="min-w-0 break-words py-2 font-semibold text-text-primary hover:text-primary hover:underline hover:underline-offset-4" to={`/admin/users/${item.id}`}>{item.username}</Link>
      </div> },
      { id: 'roles', label: 'Vai trò', render: (item) => {
        const roles = [...(item.is_admin ? ['Admin'] as const : []), ...new Set(item.detail.data?.memberships.flatMap(({ role }) => role === 'DEVELOPER' ? ['Developer' as const] : role === 'APPROVER' ? ['Approver' as const] : []))]
        return <div className="mx-auto flex max-w-52 flex-wrap justify-center gap-1.5">{roles.map((role) => <span key={role} className={`rounded-md px-2 py-1 text-xs font-semibold ${roleStyles[role]}`}>{role}</span>)}
          {item.detail.isError ? <button type="button" className="text-xs text-danger underline" onClick={() => void item.detail.refetch()}>Thử tải lại vai trò</button>
            : item.detail.isPending ? <span className="text-xs text-text-muted">Đang tải…</span> : roles.length === 0 && <span className="text-text-muted">Chưa gán</span>}</div>
      } },
      { id: 'projects', label: 'Dự án', render: (item) => {
        const projects = [...new Map(item.detail.data?.memberships.map((membership) => [membership.project_id, membership.project_name])).values()]
        return item.detail.isError ? <span className="text-text-muted">Chưa tải được</span>
          : item.detail.isPending ? <span className="text-text-muted">Đang tải…</span>
            : projects.length ? <span title={projects.join(', ')}>{projects.length} dự án</span> : <span className="text-text-secondary">{item.is_admin ? 'Toàn hệ thống' : 'Chưa gán'}</span>
      } },
      { id: 'status', label: 'Trạng thái', render: (item) => <StatusBadge status={item.archived_at ? 'ARCHIVED' : item.active ? 'ACTIVE' : 'DISABLED'} /> },
      { id: 'actions', label: 'Thao tác', render: (item) => <div className="flex justify-center"><UserActions item={item} actor={actor} disabled={disabled} onAction={(action) => onAction(item, action)} /></div> },
    ]} /></div>
}

function DirectoryPagination({ page, count, hasNext, busy, onChange }: {
  page: number; count: number; hasNext: boolean; busy: boolean; onChange: (page: number) => void
}) {
  const range = <p role="status" className="text-sm text-text-secondary">{count ? `Hiển thị ${page * PAGE_SIZE + 1}–${page * PAGE_SIZE + count}` : '0 tài khoản'}</p>
  if (!page && !hasNext) return range
  const first = Math.max(0, page - 2)
  const last = page + (hasNext ? 1 : 0)
  return <nav aria-label="Phân trang người dùng" className="flex flex-wrap items-center justify-between gap-3 border-t border-border pt-4">
    {range}<div className="flex items-center gap-1.5">
      <Button variant="secondary" className="!px-0" aria-label="Trang trước" disabled={page === 0 || busy} onClick={() => onChange(page - 1)}><ChevronLeft size={18} aria-hidden="true" /></Button>
      {first > 0 && <><Button variant="secondary" disabled={busy} onClick={() => onChange(0)}>1</Button>{first > 1 && <span aria-hidden="true" className="px-1 text-text-muted">…</span>}</>}
      {Array.from({ length: last - first + 1 }, (_, index) => first + index).map((index) => <Button key={index} variant={index === page ? 'primary' : 'secondary'} aria-label={`Trang ${index + 1}`}
        aria-current={index === page ? 'page' : undefined} disabled={busy} className="!px-2" onClick={() => onChange(index)}>{index + 1}</Button>)}
      <Button variant="secondary" className="!px-0" aria-label="Trang sau" disabled={!hasNext || busy} onClick={() => onChange(page + 1)}><ChevronRight size={18} aria-hidden="true" /></Button>
    </div>
  </nav>
}

function UserStateDialog({ item, actor, onClose, onSaved }: { item: User; actor: Me; onClose: () => void; onSaved: () => void }) {
  const { maintenance } = useSession()
  const mutation = useAdminAction()
  const action = item.active ? 'Vô hiệu hóa' : 'Kích hoạt'
  return <ConfirmDialog open action={`${action} tài khoản`} subject={item.username} confirmLabel={`Xác nhận ${action.toLocaleLowerCase('vi')}`}
    consequence={item.active ? 'Tài khoản sẽ không thể đăng nhập. Dữ liệu và lịch sử được giữ lại.' : 'Cho phép tài khoản đăng nhập trở lại.'}
    variant={item.active ? 'danger' : 'primary'} onClose={onClose} loading={mutation.pending}
    disabled={!!maintenance || !!item.archived_at || !canManageAccountState(actor, item.id, !item.active)}
    errorDetails={mutation.error ? <ErrorBanner error={mutation.error} /> : undefined}
    onConfirm={() => void mutation.run(() => adminApi.userState(item.id, !item.active), onSaved)} />
}
