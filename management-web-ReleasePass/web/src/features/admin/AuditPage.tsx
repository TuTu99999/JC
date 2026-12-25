import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Eye, Search, ShieldAlert, ShieldCheck, ShieldQuestion } from 'lucide-react'
import { useEffect, useState, type ReactNode } from 'react'
import { Button } from '@/components/ui/Button'
import { ErrorBanner } from '@/components/ErrorBanner'
import { Modal } from '@/components/ui/Modal'
import { Pagination } from '@/components/ui/Pagination'
import { CopyControl } from '@/components/ui/CopyId'
import { projectsApi } from '@/api/endpoints/phase-one'
import { adminApi } from '@/api/endpoints/admin'
import { canReadAudit } from '@/auth/permissions'
import { EmptyState, EpochTime, QueryView, ReadPage, ReadTable } from '@/components/ReadUI'
import { auditLabel, isSecurityEvent } from '@/features/dashboard/audit-labels'
import type { AuditEvent } from '@/types/admin'
import type { Me } from '@/types/phase-one'

const PAGE = 15
const secondsPerDay = 86400

// Each group matches old (CARD_REVOKED) and new (card.revoke) codes by lower-case prefix.
const groups = [
  { id: '', label: 'Tất cả', prefixes: [] },
  { id: 'release', label: 'Phát hành', prefixes: ['release', 'approval', 'rollback', 'artifact', 'apk_policy', 'challenge', 'signing', 'ci.'] },
  { id: 'deploy', label: 'Triển khai', prefixes: ['deployment', 'device', 'runner', 'environment'] },
  { id: 'card', label: 'Thẻ', prefixes: ['card', 'oracle', 'enrollment', 'profile', 'key_rotation', 'quota', 'lab_key'] },
  { id: 'account', label: 'Tài khoản', prefixes: ['auth.', 'login', 'logout', 'user', 'role_granted', 'membership', 'demo.'] },
  { id: 'system', label: 'Hệ thống', prefixes: ['audit', 'maintenance', 'project', 'notification', 'role_model'] },
] as const

const entityLabels: Record<string, string> = {
  release_request: 'Yêu cầu phát hành', artifact: 'APK', deployment: 'Triển khai', deployment_batch: 'Đợt triển khai',
  card: 'Thẻ', user: 'Tài khoản', users: 'Tài khoản', session: 'Phiên đăng nhập', project: 'Dự án', device: 'Thiết bị',
  runner: 'Runner', environment: 'Môi trường', audit_anchor: 'Điểm neo', apk_policy: 'Chính sách APK', membership: 'Vai trò',
  challenge: 'Thử thách ký', enrollment: 'Phiên cấp thẻ', profile: 'Hồ sơ', profile_change: 'Đề nghị sửa hồ sơ',
  profile_operation: 'Thao tác hồ sơ', notification: 'Thông báo', maintenance: 'Bảo trì', quota_grant: 'Hạn mức ký', system: 'Hệ thống',
}
const entityLabel = (type: string) => entityLabels[type] ?? type
const shortId = (id: string) => id.length > 14 ? `${id.slice(0, 8)}…${id.slice(-4)}` : id

function vietnamMidnight(date: string) {
  return Date.parse(date + 'T00:00:00+07:00') / 1000
}

function useDebounced(value: string, delay = 300) {
  const [settled, setSettled] = useState(value)
  useEffect(() => {
    const timer = setTimeout(() => setSettled(value), delay)
    return () => clearTimeout(timer)
  }, [value, delay])
  return settled
}

export function AuditPage({ user }: { user: Me }) {
  return <ReadPage title="Audit">
    {canReadAudit(user) && <><IntegrityPanel /><EventLog /></>}
  </ReadPage>
}

function EventLog() {
  const [search, setSearch] = useState('')
  const [group, setGroup] = useState('')
  const [project, setProject] = useState('')
  const [from, setFrom] = useState('')
  const [to, setTo] = useState('')
  const [position, setPosition] = useState({ key: '', page: 0 })
  const [open, setOpen] = useState<AuditEvent>()
  const query = useDebounced(search).trim()
  const since = from ? vietnamMidnight(from) : undefined
  const until = to ? vietnamMidnight(to) + secondsPerDay : undefined
  const invalidRange = since !== undefined && until !== undefined && since >= until
  const filters = new URLSearchParams()
  if (query) filters.set('query', query)
  for (const prefix of groups.find((item) => item.id === group)?.prefixes ?? []) filters.append('prefix', prefix)
  if (project) filters.set('project_id', project)
  if (since !== undefined) filters.set('since', String(since))
  if (until !== undefined) filters.set('until', String(until))
  const filterKey = filters.toString()
  // A new filter starts again from the first page.
  const page = position.key === filterKey ? position.page : 0
  filters.set('offset', String(page * PAGE))
  const events = useQuery({
    queryKey: ['admin-audit', filterKey, page],
    // One extra row tells whether a next page exists.
    queryFn: ({ signal }) => adminApi.audit(PAGE + 1, signal, filters),
    enabled: !invalidRange, placeholderData: keepPreviousData,
  })
  const projects = useQuery({ queryKey: ['projects'], queryFn: ({ signal }) => projectsApi.list(signal) })
  const projectName = (id: string | null) => id ? projects.data?.find((item) => item.id === id)?.name ?? id : '—'
  const filtered = search !== '' || filterKey !== ''
  const clear = () => { setSearch(''); setGroup(''); setProject(''); setFrom(''); setTo('') }

  return <section className="panel space-y-5" aria-labelledby="audit-events-title">
    <div className="flex flex-wrap items-center justify-between gap-3">
      <h2 id="audit-events-title" className="section-title">Nhật ký sự kiện</h2>
      {filtered && <Button variant="ghost" onClick={clear}>Xóa bộ lọc</Button>}
    </div>
    <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-[minmax(0,2fr)_minmax(0,1fr)_minmax(0,1fr)_minmax(0,1fr)]">
      <label className="space-y-1 text-sm font-medium md:col-span-2 xl:col-span-1"><span>Tìm kiếm</span>
        <span className="relative block">
          <Search size={16} aria-hidden="true" className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-text-secondary" />
          <input className="read-select !pl-9" type="search" value={search} onChange={(event) => setSearch(event.target.value)}
            placeholder="Người thực hiện, hành động, đối tượng, mã tra cứu" />
        </span>
      </label>
      <label className="space-y-1 text-sm font-medium"><span>Dự án</span>
        <select className="read-select" value={project} onChange={(event) => setProject(event.target.value)}>
          <option value="">Tất cả dự án</option>
          {projects.data?.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
        </select>
      </label>
      <label className="space-y-1 text-sm font-medium"><span>Từ ngày</span>
        <input className="read-select" type="date" value={from} onChange={(event) => setFrom(event.target.value)} />
      </label>
      <label className="space-y-1 text-sm font-medium"><span>Đến ngày</span>
        <input className="read-select" type="date" value={to} onChange={(event) => setTo(event.target.value)} />
      </label>
    </div>
    <div role="radiogroup" aria-label="Nhóm sự kiện" className="flex flex-wrap gap-2">
      {groups.map((item) => <button key={item.id} type="button" role="radio" aria-checked={group === item.id}
        onClick={() => setGroup(item.id)}
        className={`min-h-9 rounded-full border px-3.5 text-sm font-medium transition-colors ${group === item.id
          ? 'border-primary bg-primary text-white' : 'border-border bg-surface text-text-secondary hover:border-primary hover:text-primary-hover'}`}>
        {item.label}
      </button>)}
    </div>
    {invalidRange ? <p role="alert" className="text-sm text-destructive">Ngày kết thúc phải từ ngày bắt đầu trở đi.</p>
      : <QueryView query={events}>{(items) => {
        const rows = items.slice(0, PAGE)
        if (rows.length === 0) return <EmptyState>{filtered ? 'Không có sự kiện phù hợp.' : 'Chưa có sự kiện nào.'}</EmptyState>
        return <div className={`space-y-3 transition-opacity ${events.isPlaceholderData ? 'opacity-60' : ''}`}>
          <ReadTable label="Sự kiện audit" pagination={false} headings={['Thời điểm', 'Người thực hiện', 'Hành động', 'Đối tượng', 'Dự án', 'Chi tiết']}>
            {rows.map((item) => <tr key={item.id}>
              <td className="whitespace-nowrap text-text-secondary"><EpochTime seconds={item.created_at} /></td>
              <td><Actor event={item} /></td>
              <td><ActionCell action={item.action} /></td>
              <td><span className="block">{entityLabel(item.entity_type)}</span>
                <code className="text-xs text-text-secondary" title={item.entity_id}>{shortId(item.entity_id)}</code></td>
              <td>{projectName(item.project_id)}</td>
              <td><Button variant="ghost" onClick={() => setOpen(item)} aria-label={`Xem chi tiết sự kiện #${item.id}`}>
                <Eye size={16} aria-hidden="true" />Xem</Button></td>
            </tr>)}
          </ReadTable>
          <Pagination label="Phân trang sự kiện audit" page={page} onPageChange={(next) => setPosition({ key: filterKey, page: next })}
            hasNext={items.length > PAGE} busy={events.isFetching} />
        </div>
      }}</QueryView>}
    {open && <EventDialog event={open} project={projectName(open.project_id)} onClose={() => setOpen(undefined)} />}
  </section>
}

function Actor({ event }: { event: AuditEvent }) {
  const name = event.actor_username ?? (event.actor === 'system' ? 'Hệ thống' : event.actor.startsWith('runner:') ? 'Runner' : shortId(event.actor))
  return <span className="inline-flex items-center gap-2.5">
    <span aria-hidden="true" className="grid size-8 shrink-0 place-items-center rounded-full bg-teal-50 text-xs font-bold uppercase text-teal-800">
      {name.slice(0, 2)}</span>
    <span className="font-medium">{name}</span>
  </span>
}

function ActionCell({ action }: { action: string }) {
  const label = auditLabel(action)
  // Plain blocks follow the cell's own alignment, so label and code stay in one column.
  return <>
    <span className="block font-medium">{label}
      {isSecurityEvent(action) && <span className="ml-2 rounded-full bg-destructive/10 px-2 py-0.5 text-xs font-semibold text-destructive">Bảo mật</span>}
    </span>
    {label !== action && <code className="block text-xs text-text-secondary">{action}</code>}
  </>
}

function EventDialog({ event, project, onClose }: { event: AuditEvent; project: string; onClose: () => void }) {
  const payload = Object.keys(event.payload ?? {}).length ? JSON.stringify(event.payload, null, 2) : null
  const rows: [string, ReactNode][] = [
    ['Thời điểm', <EpochTime seconds={event.created_at} />],
    ['Người thực hiện', <><Actor event={event} />{event.actor_username && <code className="mt-1 block break-all text-xs text-text-secondary">{event.actor}</code>}</>],
    ['Hành động', <ActionCell action={event.action} />],
    ['Đối tượng', <>{entityLabel(event.entity_type)}<span className="mt-1 flex items-center gap-1"><code className="break-all text-xs">{event.entity_id}</code>
      <CopyControl value={event.entity_id} label="mã đối tượng" /></span></>],
    ['Dự án', project],
    ['Mã tra cứu', <span className="flex items-center gap-1"><code className="break-all text-xs">{event.correlation_id}</code>
      <CopyControl value={event.correlation_id} label="mã tra cứu" /></span>],
  ]
  return <Modal open onClose={onClose} title={`Sự kiện #${event.id}`}
    className="!inset-auto !left-1/2 !top-1/2 !m-0 max-h-[calc(100dvh-2rem)] w-[min(40rem,calc(100%-2rem))] -translate-x-1/2 -translate-y-1/2 overflow-y-auto !p-6 sm:!p-8"
    headerAction={<Button variant="ghost" onClick={onClose} data-initial-focus>Đóng</Button>}>
    <dl className="divide-y divide-border rounded-control border border-border">
      {rows.map(([label, value]) => <div key={label} className="grid gap-1 px-4 py-3 text-sm sm:grid-cols-[9rem_minmax(0,1fr)] sm:gap-4">
        <dt className="text-text-secondary">{label}</dt><dd className="min-w-0">{value}</dd>
      </div>)}
    </dl>
    <div className="space-y-2">
      <h3 className="text-sm font-semibold">Dữ liệu kèm theo</h3>
      {payload ? <pre className="max-h-72 overflow-auto whitespace-pre-wrap break-all rounded-control bg-surface-subtle p-4 text-xs">{payload}</pre>
        : <p className="text-sm text-text-secondary">Sự kiện này không có dữ liệu kèm theo.</p>}
    </div>
  </Modal>
}

const problemLabels = {
  MODIFIED: 'Nội dung dòng này đã bị sửa',
  MISSING_BEFORE: 'Có dòng ngay trước dòng này đã bị xóa hoặc sửa',
  ANCHOR_MISMATCH: 'Chuỗi đã bị viết lại sau điểm neo này',
  ANCHOR_FORGED: 'Chữ ký điểm neo không hợp lệ',
} as const

function IntegrityPanel() {
  // A clean check anchors the head right away; the server refuses to anchor a broken chain.
  const client = useQueryClient()
  const check = useMutation({
    mutationFn: async () => {
      const report = await adminApi.auditIntegrity()
      return report.valid ? adminApi.anchorAudit() : report
    },
    // The new anchor is itself an audit event: show it in the log below.
    onSuccess: () => client.invalidateQueries({ queryKey: ['admin-audit'] }),
  })
  const report = check.data
  const tone = !report ? 'bg-surface-subtle text-text-secondary' : report.valid ? 'bg-success-soft text-success' : 'bg-destructive/10 text-destructive'
  const Icon = !report ? ShieldQuestion : report.valid ? ShieldCheck : ShieldAlert
  return <section className="panel space-y-3 !py-4" aria-labelledby="audit-integrity">
    <div className="flex flex-wrap items-center gap-3">
      <span aria-hidden="true" className={`grid size-10 shrink-0 place-items-center rounded-xl ${tone}`}><Icon size={20} /></span>
      <div className="min-w-0 flex-1">
        <h2 id="audit-integrity" className="font-semibold">Toàn vẹn nhật ký</h2>
        <p role="status" className={`text-sm ${!report ? 'text-text-secondary' : report.valid ? 'text-success' : 'font-semibold text-destructive'}`}>
          {!report ? 'Chưa kiểm tra trong phiên này.'
            : report.valid ? <>Nguyên vẹn · {report.total.toLocaleString('vi-VN')} sự kiện · {report.anchors} điểm neo, mới nhất <EpochTime seconds={report.latest_anchor_at ?? 0} /></>
              : <>Phát hiện {report.problems.length} chỗ bị can thiệp trong {report.total.toLocaleString('vi-VN')} sự kiện</>}
        </p>
      </div>
      <Button variant={report?.valid === false ? 'primary' : 'secondary'} loading={check.isPending} loadingLabel="Đang kiểm tra…" onClick={() => check.mutate()}>
        <ShieldCheck size={16} aria-hidden="true" />{report ? 'Kiểm tra lại' : 'Kiểm tra'}</Button>
    </div>
    {check.error && <ErrorBanner error={check.error} />}
    {report && report.problems.length > 0 && <details open className="space-y-3">
      <summary className="cursor-pointer text-sm font-medium">Xem chi tiết các chỗ bị can thiệp</summary>
      <ReadTable label="Chỗ bị can thiệp" headings={['Sự kiện', 'Vấn đề', 'Hành động', 'Người thực hiện', 'Thời điểm']}>
        {report.problems.map((problem) => <tr key={problem.kind + problem.id}>
          <td><code>#{problem.id}</code></td><td className="font-medium text-destructive">{problemLabels[problem.kind]}</td>
          <td>{auditLabel(problem.action)}</td><td>{problem.actor}</td><td><EpochTime seconds={problem.created_at} /></td>
        </tr>)}
      </ReadTable>
    </details>}
  </section>
}
