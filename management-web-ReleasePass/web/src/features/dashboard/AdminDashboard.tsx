import { useQuery } from '@tanstack/react-query'
import { CreditCard, Layers, ShieldCheck, UsersRound, type LucideIcon } from 'lucide-react'
import { Link } from 'react-router-dom'
import { ApiError } from '@/api/client'
import { adminApi } from '@/api/endpoints/admin'
import { EpochTime, QueryView } from '@/components/ReadUI'
import { PageHeader } from '@/components/ui/PageHeader'
import { AdminWork } from './AdminWork'
import { RecentActivity, RecentCards } from './DashboardActivity'
import { dashboardTones as tones } from './dashboard-utils'

export function AdminDashboard() {
  const overview = useQuery({ queryKey: ['admin-overview'], queryFn: ({ signal }) => adminApi.overview(signal),
    refetchInterval: ({ state }) => state.error instanceof ApiError && [401, 403].includes(state.error.status) ? false : 30_000,
    refetchIntervalInBackground: false })
  return <div className="space-y-6">
    <PageHeader title="Tổng quan" />
    <QueryView query={overview}>{(data) => <>
      <section aria-labelledby="system-figures">
        <h2 id="system-figures" className="sr-only">Số liệu hệ thống</h2>
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          <Metric to="/admin/users" label="Tài khoản" value={data.users} detail={`${data.active_users} hoạt động`} icon={UsersRound} />
          <Metric to="/admin/projects" label="Dự án" value={data.projects} icon={Layers} />
          <Metric to="/admin/cards" label="Thẻ hoạt động" value={data.active_cards} icon={CreditCard} />
          <Metric to="/admin/cards" label="Thẻ cần kiểm tra" value={data.warning_cards} icon={ShieldCheck}
            tone={data.warning_cards ? 'amber' : 'teal'} title="PIN hoặc khóa ký hết hạn, chưa đăng ký hoặc đến hạn trong 14 ngày" />
        </div>
      </section>
      <AdminWork data={data} />
      <div className="grid items-stretch gap-4 xl:grid-cols-2">
        <RecentCards items={data.self_issued} />
        <RecentActivity items={data.recent_activity} checkedAt={data.checked_at} />
      </div>
      <p className="text-xs text-text-secondary">Cập nhật lúc <EpochTime seconds={data.checked_at} /></p>
    </>}</QueryView>
  </div>
}

function Metric({ to, label, value, detail, icon: Icon, tone = 'slate', title }: {
  to: string; label: string; value: number; detail?: string; icon: LucideIcon; tone?: keyof typeof tones; title?: string
}) {
  return <Link to={to} title={title} className={`flex min-w-0 items-start gap-4 rounded-panel border border-border p-5 transition-colors hover:border-primary/60 ${tone === 'teal' ? 'bg-primary-soft/60' : tone === 'amber' ? 'bg-amber-50/60' : 'bg-surface'}`}>
    <span className={`grid size-12 shrink-0 place-items-center rounded-xl ${tones[tone]}`}><Icon size={26} aria-hidden="true" /></span>
    <div className="min-w-0 space-y-1">
      <p className="text-sm font-medium text-text-secondary">{label}</p>
      <p className="text-3xl font-bold tracking-tight tabular-nums">{value}</p>
      {detail && <p className="text-xs text-text-secondary">{detail}</p>}
    </div>
  </Link>
}
