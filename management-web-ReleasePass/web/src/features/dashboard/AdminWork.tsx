import { Activity, Check, ChevronRight, CreditCard, KeyRound, LockKeyhole, ShieldCheck, UserRound, type LucideIcon } from 'lucide-react'
import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import type { AdminOverview } from '@/types/admin'
import { cardLink, dashboardTones as tones } from './dashboard-utils'

export function AdminWork({ data }: { data: AdminOverview }) {
  const unknown = data.deployments.reduce((sum, row) => sum + row.unknown, 0)
  const started = data.deployments.reduce((sum, row) => sum + row.started, 0)
  const recovery = data.recovery_requests[0]
  const idle = data.pending_recovery + (data.pending_unlock ?? 0) + data.without_role.count + data.without_card.count + data.warning_cards + unknown + started === 0
  return <section className="panel" aria-labelledby="admin-work">
    <h2 id="admin-work" className="section-title mb-3">Việc cần xử lý</h2>
    {idle && <p className="flex items-center gap-2 py-4 text-sm text-text-secondary"><Check size={18} aria-hidden="true" className="text-success" />Chưa có việc cần xử lý.</p>}
    <div className="divide-y divide-border/60">
      {data.pending_recovery > 0 && <WorkItem label="Khôi phục PIN" count={`${data.pending_recovery} chờ duyệt`} icon={LockKeyhole} tone="amber"
        to={recovery ? cardLink(recovery.card_id, 'recovery') : '/admin/cards'} action="Xem yêu cầu">
        {data.recovery_requests.length > 1 && <div className="flex flex-wrap gap-x-4 gap-y-2">{data.recovery_requests.map((item) =>
          <Link key={item.id} className="read-link" to={cardLink(item.card_id, 'recovery')}>{item.owner_username}</Link>)}</div>}
      </WorkItem>}
      {(data.pending_unlock ?? 0) > 0 && <WorkItem label="Mở khóa thẻ" count={`${data.pending_unlock} chờ duyệt`} icon={LockKeyhole} tone="amber"
        to={data.unlock_requests?.[0] ? cardLink(data.unlock_requests[0].card_id, 'unlock') : '/admin/cards'} action="Xem yêu cầu">
        {(data.unlock_requests?.length ?? 0) > 1 && <div className="flex flex-wrap gap-x-4 gap-y-2">{data.unlock_requests?.map((item) =>
          <Link key={item.id} className="read-link" to={cardLink(item.card_id, 'unlock')}>{item.owner_username}</Link>)}</div>}
      </WorkItem>}
      {data.without_role.count > 0 && <WorkItem label="Chưa phân vai trò" count={`${data.without_role.count} tài khoản`} icon={UserRound} tone="blue"
        to="/admin/projects" action="Phân vai trò" />}
      {data.without_card.count > 0 && <WorkItem label="Chưa tạo thẻ" count={`${data.without_card.count} tài khoản`} icon={CreditCard}
        to="/admin/users" action="Xem tài khoản" />}
      {data.pin_warnings > 0 && <WorkItem label="PIN sắp hoặc đã hết hạn" count={`${data.pin_warnings} thẻ`} icon={KeyRound} tone="amber"
        to="/admin/cards" action="Xem thẻ" />}
      {data.key_warnings > 0 && <WorkItem label="Khóa ký cần kiểm tra" count={`${data.key_warnings} thẻ`} icon={ShieldCheck} tone="amber"
        to="/admin/cards" action="Xem thẻ" />}
      {unknown > 0 && <DeploymentWork data={data} status="UNKNOWN" count={unknown} />}
      {started > 0 && <DeploymentWork data={data} status="STARTED" count={started} />}
    </div>
  </section>
}

function DeploymentWork({ data, status, count }: { data: AdminOverview; status: 'UNKNOWN' | 'STARTED'; count: number }) {
  const items = data.deployments.filter((row) => status === 'UNKNOWN' ? row.unknown > 0 : row.started > 0)
  const destination = (id: string) => `/deployments?${new URLSearchParams({ project: id, status })}`
  return <WorkItem label={status === 'UNKNOWN' ? 'Triển khai chưa rõ kết quả' : 'Triển khai đang chạy'} count={`${count} lượt`}
    icon={Activity} tone={status === 'UNKNOWN' ? 'amber' : 'blue'} to={destination(items[0].project_id)} action="Xem triển khai">
    {items.length > 1 && <div className="flex flex-wrap gap-x-4 gap-y-2">{items.map((row) =>
      <Link key={row.project_id} className="read-link" to={destination(row.project_id)}>{row.project_name}</Link>)}</div>}
  </WorkItem>
}

function WorkItem({ label, count, to, action, icon: Icon, tone = 'slate', children }: {
  label: string; count: string; to: string; action: string; icon: LucideIcon; tone?: keyof typeof tones; children?: ReactNode
}) {
  return <div className="py-3 text-sm">
    <div className="flex flex-wrap items-center gap-3">
      <span className={`grid size-10 shrink-0 place-items-center rounded-xl ${tones[tone]}`}><Icon size={21} aria-hidden="true" /></span>
      <div className="flex min-w-0 flex-1 flex-wrap items-center gap-x-4 gap-y-2">
        <span className="font-semibold sm:min-w-40">{label}</span>
        <span className={`rounded-full px-2.5 py-1 text-xs font-semibold tabular-nums ${tones[tone]}`}>{count}</span>
      </div>
      <Link className="ml-auto inline-flex min-h-11 items-center gap-1 rounded-lg font-semibold text-primary-hover hover:underline"
        to={to} aria-label={`${action} · ${label}`}>{action}<ChevronRight size={17} aria-hidden="true" /></Link>
    </div>
    {children && <div className="mt-1 pl-[52px] text-xs">{children}</div>}
  </div>
}
