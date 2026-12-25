import { useQuery } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { Link, Navigate, useSearchParams } from 'react-router-dom'
import { developerApi } from '@/api/endpoints/developer'
import { canCreateRequest, canCreateRollback, hasProjectRole } from '@/auth/permissions'
import { EmptyState, EpochTime, QueryView, ReadTable, StatusBadge } from '@/components/ReadUI'
import { useSession } from '@/auth/session-context'
import { PageHeader } from '@/components/ui/PageHeader'
import { History, Plus, Search } from 'lucide-react'
import { requestLabels, type Me } from '@/types/phase-one'
import { actionLabels } from './request-labels'
import { useProjectMembers } from './useProjectMembers'

import { PAGE_SIZE as pageSize } from '@/lib/pagination'
import { Pagination } from '@/components/ui/Pagination'

export function RequestsPage({ projectId, user }: { projectId: string; projectName?: string; user?: Me }) {
  const [search, setSearch] = useSearchParams()
  const artifactId = search.get('artifact') ?? undefined
  const statuses = search.getAll('status')
  const [term, setTerm] = useState('')
  const [q, setQuery] = useState('')
  const [offset, setOffset] = useState(0)
  // Search as the user types, once they pause briefly.
  useEffect(() => {
    const next = term.trim()
    if (next === q) return
    const timer = setTimeout(() => { setQuery(next); setOffset(0) }, 300)
    return () => clearTimeout(timer)
  }, [term, q])
  const name = useProjectMembers(projectId)
  const requests = useQuery({
    queryKey: ['release-requests', projectId, 'page', statuses, q, offset, pageSize],
    queryFn: ({ signal }) => developerApi.requests(projectId, statuses, q, offset, pageSize, signal),
  })

  const newPath = `/projects/${projectId}/requests/new`
  // Old links (/requests?artifact=…) open the new-request page with that APK.
  if (artifactId) return <Navigate to={`${newPath}?artifact=${encodeURIComponent(artifactId)}`} replace />
  const canCreate = !!user && canCreateRequest(user, projectId)
  const canRollback = !!user && hasProjectRole(user, projectId, 'DEVELOPER') && canCreateRollback(user, projectId)
  const status = statuses.length > 1 ? 'pending' : statuses[0] ?? ''
  function update(change: (next: URLSearchParams) => void) {
    const next = new URLSearchParams(search)
    change(next)
    setOffset(0)
    setSearch(next)
  }

  return <div className="space-y-6">
    <PageHeader title="Yêu cầu phát hành" action={canCreate && <CreateLinks to={newPath} rollback={canRollback} />} />
    <section className="panel space-y-5">
      <div className="grid items-center gap-3 lg:grid-cols-[minmax(12rem,1fr)_18rem]">
        <form role="search" className="min-w-0" onSubmit={(event) => event.preventDefault()}>
          <label className="relative block min-w-0"><span className="sr-only">Phiên bản hoặc package</span>
            <Search size={20} aria-hidden="true" className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-text-muted" />
            <input type="search" className="read-select !pl-11" placeholder="Tìm theo phiên bản hoặc package…" value={term}
              onChange={(event) => setTerm(event.target.value)} />
          </label>
        </form>
        <label><span className="sr-only">Trạng thái</span>
          <select aria-label="Trạng thái" className="read-select" value={status} onChange={(event) => update((next) => {
            next.delete('status')
            if (event.target.value === 'pending') {
              next.append('status', 'PENDING_APPROVAL')
              next.append('status', 'PARTIALLY_APPROVED')
            } else if (event.target.value) next.set('status', event.target.value)
          })}>
            <option value="pending">Đang chờ duyệt (kể cả đã ký một phần)</option>
            <option value="">Tất cả trạng thái</option>
            {Object.entries(requestLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
        </label>
      </div>
      <QueryView query={requests}>{({ items, total }) => <>
        {items.length === 0 ? <EmptyState>Không có yêu cầu khớp bộ lọc.</EmptyState> :
          <ReadTable pagination={false} label="Danh sách yêu cầu" headings={['Yêu cầu', 'Hành động', 'Trạng thái', 'Người tạo', 'Người duyệt', 'Cập nhật']}>
            {items.map((item) => <tr key={item.id}>
              <td><Link className="read-link" to={'/requests/' + item.id}>{item.reason || item.release_id}</Link></td>
              <td className="whitespace-nowrap">{actionLabels[item.action]}</td>
              <td className="whitespace-nowrap"><StatusBadge status={item.status} /></td>
              <td className="break-words">{name(item.requester_id)}</td>
              <td className="break-words">{item.approver_ids?.map(name).join(', ') ?? name(item.approver_id)}</td>
              <td className="whitespace-nowrap"><EpochTime seconds={item.updated_at} /></td>
            </tr>)}
          </ReadTable>}
        <Pagination label="Trang yêu cầu" page={offset / pageSize} total={total}
          onPageChange={(page) => setOffset(page * pageSize)} busy={requests.isFetching} />
      </>}</QueryView>
    </section>
  </div>
}

function CreateLinks({ to, rollback }: { to: string; rollback: boolean }) {
  const { maintenance } = useSession()
  const off = maintenance ? 'pointer-events-none opacity-50' : ''
  return <>
    {rollback && <Link className={`ui-button border-control-border bg-surface hover:bg-surface-subtle ${off}`}
      aria-disabled={!!maintenance || undefined} to={to + '?mode=rollback'}><History size={20} aria-hidden="true" />Rollback</Link>}
    <Link className={`ui-button bg-primary text-white hover:bg-primary-hover ${off}`}
      aria-disabled={!!maintenance || undefined} to={to}><Plus size={20} aria-hidden="true" />Tạo yêu cầu</Link>
  </>
}
