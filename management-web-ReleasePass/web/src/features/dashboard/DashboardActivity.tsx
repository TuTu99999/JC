import { useQuery } from '@tanstack/react-query'
import { Activity, ArrowUpRight, ChevronRight, ShieldCheck } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ApiError } from '@/api/client'
import { cardsApi } from '@/api/endpoints/cards'
import type { AdminOverview } from '@/types/admin'
import { cardLink, dashboardTones as tones } from './dashboard-utils'
import { auditLabel, isSecurityEvent } from './audit-labels'

const routineActions = new Set(['auth.login', 'auth.logout'])

export function RecentCards({ items }: { items: AdminOverview['self_issued'] }) {
  return <section className="panel space-y-3" aria-labelledby="recent-cards">
    <div className="flex flex-wrap items-center justify-between gap-2">
      <h2 id="recent-cards" className="section-title">Thẻ cấp gần đây</h2>
      <Link className="inline-flex min-h-11 items-center gap-1 rounded-lg text-sm font-semibold text-primary-hover hover:underline" to="/admin/cards">Xem tất cả<ChevronRight size={17} aria-hidden="true" /></Link>
    </div>
    {items.length ? <ul className="divide-y divide-border/60">{items.slice(0, 5).map((item) => <li key={item.card_id}>
      <Link className="group -mx-2 flex items-center gap-3 rounded-xl px-2 py-3 hover:bg-surface-subtle" to={cardLink(item.card_id, 'profile')}
        aria-label={`Xem hồ sơ ${item.display_name || item.owner_username}`}>
        <Thumbnail cardId={item.card_id} hasPhoto={item.has_photo} name={item.display_name || item.owner_username} />
        <div className="min-w-0 flex-1 space-y-1">
          <p className="font-semibold group-hover:text-primary-hover">{item.display_name || item.owner_username}</p>
          <p className="text-xs text-text-secondary">{item.employee_code || item.owner_username}</p>
        </div>
        <span className="shrink-0 rounded-full bg-success-soft px-2.5 py-1 text-xs font-semibold text-success">Đã cấp</span>
      </Link>
    </li>)}</ul> : <p className="py-4 text-sm text-text-secondary">Chưa có thẻ cấp gần đây.</p>}
  </section>
}

function Thumbnail({ cardId, hasPhoto, name }: { cardId: string; hasPhoto: boolean; name: string }) {
  const photo = useQuery({ queryKey: ['admin-card-photo', cardId], enabled: hasPhoto, gcTime: 0,
    queryFn: async ({ signal }) => {
      try { return await cardsApi.photo(cardId, signal) }
      catch (error) { if (error instanceof ApiError && error.status === 404) return null; throw error }
    } })
  const [url, setUrl] = useState<string>()
  useEffect(() => {
    if (!photo.data) return
    const objectUrl = URL.createObjectURL(photo.data)
    setUrl(objectUrl)
    return () => URL.revokeObjectURL(objectUrl)
  }, [photo.data])
  const initials = name.trim().split(/\s+/).slice(-2).map((part) => part[0]).join('').toLocaleUpperCase('vi')
  return url ? <img src={url} alt={`Ảnh hồ sơ của ${name}`} className="size-11 shrink-0 rounded-full border border-border object-cover" />
    : <span aria-hidden="true" className="grid size-11 shrink-0 place-items-center rounded-full bg-teal-50 text-sm font-bold text-teal-800">{initials}</span>
}

export function RecentActivity({ items, checkedAt }: { items: AdminOverview['recent_activity']; checkedAt: number }) {
  const meaningful = items.filter((item) => !routineActions.has(item.action)).slice(0, 5)
  return <section className="panel space-y-3" aria-labelledby="recent-activity">
    <div className="flex flex-wrap items-center justify-between gap-2">
      <h2 id="recent-activity" className="section-title">Hoạt động gần đây</h2>
      <Link className="inline-flex min-h-11 items-center gap-1 rounded-lg text-sm font-semibold text-primary-hover hover:underline" to="/admin/audit">Xem nhật ký<ArrowUpRight size={16} aria-hidden="true" /></Link>
    </div>
    {meaningful.length ? <ul className="divide-y divide-border/60">{meaningful.map((item) => {
      const security = isSecurityEvent(item.action)
      return <li key={item.id} className="flex items-start gap-3 py-3 text-sm">
        <span className={`mt-0.5 grid size-9 shrink-0 place-items-center rounded-full ${security ? tones.amber : tones.teal}`}>
          {security ? <ShieldCheck size={18} aria-label="Bảo mật" /> : <Activity size={18} aria-hidden="true" />}
        </span>
        <div className="min-w-0 flex-1 space-y-1">
          <p className="font-medium">{auditLabel(item.action)}</p>
          <p className="text-xs text-text-secondary">{item.actor_username}</p>
        </div>
        <RelativeTime seconds={item.created_at} checkedAt={checkedAt} />
      </li>
    })}</ul> : <p className="py-4 text-sm text-text-secondary">Chưa có hoạt động.</p>}
  </section>
}

function RelativeTime({ seconds, checkedAt }: { seconds: number; checkedAt: number }) {
  const elapsed = Math.max(0, checkedAt - seconds)
  const [amount, unit] = elapsed < 3600 ? [Math.floor(elapsed / 60), 'minute'] as const
    : elapsed < 86400 ? [Math.floor(elapsed / 3600), 'hour'] as const : [Math.floor(elapsed / 86400), 'day'] as const
  return <span className="shrink-0 pt-1 text-xs text-text-secondary" title={new Date(seconds * 1000).toLocaleString('vi-VN', { timeZone: 'Asia/Ho_Chi_Minh' })}>
    <time dateTime={new Date(seconds * 1000).toISOString()}>{elapsed < 60 ? 'Vừa xong' : new Intl.RelativeTimeFormat('vi').format(-amount, unit)}</time>
  </span>
}
