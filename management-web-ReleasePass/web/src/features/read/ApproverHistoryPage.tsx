import { useQuery } from '@tanstack/react-query'
import { Link, useSearchParams } from 'react-router-dom'
import { activityApi, type Activity } from '@/api/endpoints/activity'
import { DownloadButton } from '@/components/DownloadButton'
import { EmptyState, QueryView, StatusBadge } from '@/components/ReadUI'
import { PageHeader } from '@/components/ui/PageHeader'
import { formatClock, formatEpochSeconds, formatVietnamDay, vietnamDayKey } from '@/lib/format'
import { Rocket, RotateCcw, ShieldCheck, ShieldX, X } from 'lucide-react'
import { Pagination } from '@/components/ui/Pagination'
import type { Me } from '@/types/phase-one'
import { PAGE_SIZE } from '@/lib/pagination'

const kinds = [['', 'Tất cả'], ['SIGNING', 'Ký duyệt / hủy duyệt'],
  ['DEPLOYMENT', 'Triển khai / rollback']] as const
const actions: Record<string, string> = {
  APPROVED: 'Ký duyệt', REVOKED: 'Hủy duyệt',
  PREPARED_RELEASE: 'Chuẩn bị triển khai', STARTED_RELEASE: 'Bắt đầu triển khai', FINISHED_RELEASE: 'Kết quả triển khai',
  PREPARED_ROLLBACK: 'Chuẩn bị rollback', STARTED_ROLLBACK: 'Bắt đầu rollback', FINISHED_ROLLBACK: 'Kết quả rollback',
}

export function ApproverHistoryPage({ user }: { user: Me }) {
  const [search, setSearch] = useSearchParams()
  const project = search.get('project') ?? ''
  const kind = kinds.some(([value]) => value === search.get('kind')) ? search.get('kind') ?? '' : ''
  const from = search.get('from') ?? ''
  const to = search.get('to') ?? ''
  const index = Number(search.get('page') ?? 0)
  const page = Number.isSafeInteger(index) && index >= 0 ? index : 0
  const allowed = user.projects.filter((item) => item.roles.includes('APPROVER'))
  const invalidRange = !!from && !!to && from > to
  const params = new URLSearchParams()
  if (kind) params.set('kind', kind)
  if (project) params.set('project_id', project)
  if (from) params.set('from_time', String(Date.parse(from + 'T00:00:00+07:00') / 1000))
  if (to) params.set('to_time', String(Date.parse(to + 'T00:00:00+07:00') / 1000 + 86400))
  const filters = params.toString()
  const query = useQuery({ queryKey: ['approver-activity', filters, page], enabled: !invalidRange,
    queryFn: ({ signal }) => activityApi.list(new URLSearchParams({ ...Object.fromEntries(params),
      offset: String(page * PAGE_SIZE), limit: String(PAGE_SIZE) }), signal) })
  function change(name: string, value: string) {
    const next = new URLSearchParams(search)
    if (value) next.set(name, value); else next.delete(name)
    if (name !== 'page') next.delete('page')
    setSearch(next)
  }
  const active = !!(kind || project || from || to)
  return <div className="space-y-6">
    <PageHeader title="Lịch sử" action={!invalidRange && <DownloadButton fetchFile={() => activityApi.download(new URLSearchParams(filters))}
      filename="releasepass-history.csv" label="Tải CSV" />} />
    <section aria-labelledby="history-timeline" className="panel min-w-0 space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <h2 id="history-timeline" className="section-title">Dòng thời gian phát hành</h2>
        {active && <button type="button" className="inline-flex items-center gap-1.5 text-sm font-medium text-text-secondary hover:text-primary-hover"
          onClick={() => setSearch(new URLSearchParams())}><X size={16} aria-hidden="true" />Xóa bộ lọc</button>}
      </div>
      <div className="grid gap-3 rounded-control border border-border bg-surface-subtle p-4 sm:grid-cols-2 xl:grid-cols-4">
        <label className="grid gap-1 text-sm font-medium">Loại hoạt động<select className="read-select" value={kind} onChange={(e) => change('kind', e.target.value)}>
          {kinds.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select></label>
        <label className="grid gap-1 text-sm font-medium">Dự án<select className="read-select" value={project} onChange={(e) => change('project', e.target.value)}>
          <option value="">Tất cả dự án</option>{allowed.map((item) => <option key={item.project_id} value={item.project_id}>{item.project_name}</option>)}
        </select></label>
        <label className="grid gap-1 text-sm font-medium">Từ ngày<input className="read-select" type="date" value={from} max={to || undefined} onChange={(e) => change('from', e.target.value)} /></label>
        <label className="grid gap-1 text-sm font-medium">Đến ngày<input className="read-select" type="date" value={to} min={from || undefined} onChange={(e) => change('to', e.target.value)} /></label>
      </div>
      {invalidRange ? <p role="alert" className="text-sm text-danger">Ngày bắt đầu phải trước hoặc bằng ngày kết thúc.</p> :
        <QueryView query={query}>{(data) => <>
          {data.items.length ? <>
            <ol className="min-w-0" aria-label="Hoạt động phát hành">
              {data.items.map((item, index) => <ActivityRow key={item.id} item={item} showProject={allowed.length > 1}
                day={index === 0 || vietnamDayKey(data.items[index - 1].occurred_at) !== vietnamDayKey(item.occurred_at) ? formatVietnamDay(item.occurred_at) : undefined} />)}
            </ol>
          </> : <EmptyState>Chưa có hoạt động phù hợp.</EmptyState>}
          <Pagination label="Phân trang lịch sử" page={page} total={data.total} busy={query.isFetching}
            onPageChange={(value) => change('page', value ? String(value) : '')} />
        </>}</QueryView>}
    </section>
  </div>
}

function look(action: string) {
  if (action === 'APPROVED') return { Icon: ShieldCheck, tone: 'bg-success/10 text-success' }
  if (action === 'REVOKED') return { Icon: ShieldX, tone: 'bg-danger/10 text-danger' }
  if (action.endsWith('_ROLLBACK')) return { Icon: RotateCcw, tone: 'bg-amber-100 text-amber-800' }
  return { Icon: Rocket, tone: 'bg-primary-soft text-primary-hover' }
}

function ActivityRow({ item, day, showProject }: { item: Activity; day?: string; showProject: boolean }) {
  const { Icon, tone } = look(item.action)
  return <li className="min-w-0">
    {day && <p className="mb-2 mt-4 text-xs font-bold uppercase tracking-wide text-text-secondary first:mt-0">{day}</p>}
    <div className="relative flex min-w-0 gap-4 pb-5">
      <span aria-hidden="true" className="absolute bottom-0 left-5 top-11 w-px bg-border" />
      <span aria-hidden="true" className={`flex size-10 shrink-0 items-center justify-center rounded-full ${tone}`}><Icon size={20} /></span>
      <div className="min-w-0 flex-1 rounded-control border border-border bg-surface p-4 transition-colors hover:bg-surface-subtle">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2"><h3 className="font-semibold">{actions[item.action] ?? item.action}</h3><StatusBadge status={item.status} /></div>
          <time dateTime={new Date(item.occurred_at * 1000).toISOString()} title={formatEpochSeconds(item.occurred_at)}
            className="text-sm text-text-secondary">{formatClock(item.occurred_at)}</time>
        </div>
        <p className="mt-1 break-words text-sm text-text-secondary">{[showProject && item.project_name, item.package_name, item.version_name].filter(Boolean).join(' · ')}</p>
        <div className="mt-2 flex flex-wrap items-start gap-x-4 gap-y-2 text-sm">
          {item.request_id && <Link className="read-link" to={`/requests/${item.request_id}/history`}>{item.request_reason || 'Nhật ký yêu cầu'}</Link>}
          {item.deployment_id && <Link className="read-link" to={`/deployments/${item.deployment_id}`}>Xem triển khai</Link>}
        </div>
      </div>
    </div>
  </li>
}
