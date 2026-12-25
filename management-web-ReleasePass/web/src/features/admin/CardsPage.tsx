import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { ArrowLeft, CalendarClock, Cpu, KeyRound, ShieldCheck, ShieldOff } from 'lucide-react'
import { Link, Navigate, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { adminApi } from '@/api/endpoints/admin'
import { cardsApi, type CardRecord } from '@/api/endpoints/cards'
import { canManageCards, canReadAudit } from '@/auth/permissions'
import { useSession } from '@/auth/session-context'
import { ErrorBanner } from '@/components/ErrorBanner'
import { CopyField, EpochTime, HashText, QueryView, ReadTable } from '@/components/ReadUI'
import { Button } from '@/components/ui/Button'
import { ConfirmDialog } from '@/components/ui/ConfirmDialog'
import { DataTable } from '@/components/ui/DataTable'
import { PageHeader } from '@/components/ui/PageHeader'
import { PersonLabel } from '@/components/ui/PersonLabel'
import { StatusBadge } from '@/components/ui/StatusBadge'
import { Tabs } from '@/components/ui/Tabs'
import { AdminPinRecovery } from '@/features/cards/AdminPinRecovery'
import { CardProfile } from '@/features/cards/CardProfile'
import type { Me } from '@/types/phase-one'
import { AdminForm } from './AdminForm'
import { useAdminAction } from './useAdminAction'

export function CardsPage({ user }: { user: Me }) {
  const { cardId } = useParams()
  const navigate = useNavigate()
  const [search, setSearch] = useSearchParams()
  const cards = useQuery({ queryKey: ['cards', 'registry'], queryFn: ({ signal }) => cardsApi.list(signal) })
  const activeTab = search.get('tab') ?? 'info'
  const selected = cardId ?? search.get('card')
  const ownerQuery = search.get('owner_query')
  const changeId = search.get('change') ?? undefined
  if (!cardId && selected) {
    const next = new URLSearchParams(search); next.delete('card')
    return <Navigate to={{ pathname: `/admin/cards/${encodeURIComponent(selected)}`, search: next.toString() }} replace />
  }
  const listSearch = new URLSearchParams(search)
  for (const key of ['card', 'tab', 'change']) listSearch.delete(key)
  const returnTo = '/admin/cards' + (listSearch.size ? '?' + listSearch.toString() : '')
  return <div className="space-y-6">
    {!selected && <PageHeader title="Quản lý thẻ" />}
    <QueryView query={cards}>{(items) => {
      const card = items.find(({ id }) => id === selected)
      return <>
        {!selected && ownerQuery && <p>Chủ thẻ: {ownerQuery}. <Link className="read-link" to="/admin/cards">Xem tất cả thẻ</Link></p>}
        {!selected && <div className="[&_th]:text-center [&_td]:text-center [&_td_code]:mx-auto"><DataTable label="Danh sách thẻ" rows={ownerQuery ? items.filter((item) => item.owner_username === ownerQuery) : items} rowKey={(item) => item.id} emptyMessage="Chưa có thẻ đăng ký."
          columns={[
            { id: 'owner', label: 'Chủ thẻ', render: (item) => <PersonLabel name={item.owner_display_name} username={item.owner_username} /> },
            { id: 'id', label: 'Mã thẻ', render: (item) => <code className="block max-w-44 break-all text-xs text-text-secondary">{item.id}</code> },
            { id: 'status', label: 'Trạng thái', render: (item) => <StatusBadge status={item.status} /> },
            { id: 'pin', label: 'Hạn PIN', render: (item) => <CardExpiry status={item.pin_status} expires={item.pin_expires_at} revoked={item.status === 'REVOKED'} /> },
            { id: 'key', label: 'Hạn khóa ký', render: (item) => <CardExpiry status={item.key_status} expires={item.key_expires_at} revoked={item.status === 'REVOKED'} /> },
            { id: 'detail', label: 'Chi tiết', render: (item) => <Button variant="secondary" onClick={() => {
              navigate({ pathname: `/admin/cards/${encodeURIComponent(item.id)}`, search: listSearch.toString() })
            }}>Xem chi tiết<span className="sr-only"> {item.owner_username}</span></Button> },
          ]} /></div>}
        {selected && !card && <div className="panel space-y-4"><PageHeader title="Không tìm thấy thẻ" /><Link className="read-link" to={returnTo}>Về danh sách thẻ</Link></div>}
        {card && <CardDetail key={card.id} card={card} user={user} tab={activeTab} change={changeId} returnTo={returnTo}
          onTab={(tab) => setSearch({ ...Object.fromEntries(listSearch), tab, ...(changeId ? { change: changeId } : {}) }, { replace: true })}
          onChange={(change) => setSearch({ ...Object.fromEntries(listSearch), tab: 'profile', ...(change ? { change } : {}) }, { replace: true })} />}
      </>
    }}</QueryView>
  </div>
}

function CardExpiry({ status, expires, revoked = false }: { status: CardRecord['pin_status']; expires: number; revoked?: boolean }) {
  return <div className={`grid gap-1 ${revoked ? 'text-text-muted' : ''}`}>{!revoked && <span><StatusBadge status={status} /></span>}<EpochTime seconds={expires} /></div>
}

function CardDetail({ card, user, tab, change, onTab, onChange, returnTo }: {
  card: CardRecord; user: Me; tab: string; change?: string; returnTo: string
  onTab: (value: string) => void; onChange: (value?: string) => void
}) {
  const { maintenance } = useSession()
  const client = useQueryClient()
  const [confirming, setConfirming] = useState(false)
  const [reasonError, setReasonError] = useState('')
  const revoke = useAdminAction()
  const revoked = card.status === 'REVOKED'
  const synced = card.revocation_synced_to_card_at
  const canWrite = canManageCards(user) && !maintenance
  const name = card.owner_display_name || card.owner_username
  const initials = name.trim().split(/\s+/).slice(0, 2).map((part) => Array.from(part)[0]).join('').toLocaleUpperCase('vi')
  function refresh() {
    for (const key of [['admin-card', card.id], ['cards'], ['card-notices'], ['admin-audit'], ['admin-overview'], ['card-history', card.id]]) {
      void client.invalidateQueries({ queryKey: key })
    }
  }
  return <section className="mx-auto w-full max-w-7xl space-y-6" aria-label="Chi tiết thẻ">
    <nav aria-label="Đường dẫn thẻ" className="flex min-h-10 items-center gap-3 text-sm text-text-secondary">
      <Link className="inline-flex min-h-11 items-center gap-2 rounded-control font-medium text-primary-hover hover:underline" to={returnTo}>
        <ArrowLeft size={17} aria-hidden="true" />Quản lý thẻ</Link><span aria-hidden="true">/</span><span>Chi tiết thẻ</span>
    </nav>
    <header className="rounded-2xl border border-border bg-surface p-5 sm:p-7">
      <div className="flex flex-col gap-5 lg:flex-row lg:items-center lg:justify-between">
        <div className="flex min-w-0 items-center gap-4">
          <span aria-hidden="true" className={`grid size-16 shrink-0 place-items-center rounded-2xl text-xl font-semibold ${revoked ? 'bg-slate-100 text-slate-500' : 'bg-primary-soft text-primary-hover'}`}>{initials}</span>
          <div className="min-w-0 space-y-2"><div className="flex flex-wrap items-center gap-x-3 gap-y-2"><h1 className="break-words text-page font-bold">{name}</h1><StatusBadge status={card.status} /></div>
            <p className="break-all text-sm text-text-secondary">@{card.owner_username}</p></div>
        </div>
        <div className="flex min-w-0 flex-col gap-3 sm:flex-row sm:items-center lg:max-w-xl">
          <div className="min-w-0 rounded-xl bg-surface-subtle px-4 py-3">
            <p className="flex items-center gap-2 text-xs font-medium text-text-secondary"><Cpu size={15} aria-hidden="true" />Mã thẻ</p>
            <div className="mt-1 flex min-w-0 items-center gap-2"><code className="min-w-0 break-all text-sm font-medium">{card.id}</code><CopyField value={card.id} label="Card ID" /></div>
          </div>
          {!revoked && canManageCards(user) && <Button variant="secondary" className="shrink-0 !border-rose-200 !text-rose-700 hover:!bg-rose-50" disabled={!canWrite}
            onClick={() => { setReasonError(''); setConfirming(true) }}><ShieldOff size={17} aria-hidden="true" />Thu hồi thẻ</Button>}
        </div>
      </div>
    </header>
    <Tabs variant="underline" label="Chi tiết thẻ" value={tab} onChange={onTab} items={[
      { id: 'info', label: 'Thông tin', content: <div className="grid items-start gap-5 xl:grid-cols-[1.15fr_1fr]">
        <section className="panel !p-5 sm:!p-6" aria-label="Hiệu lực thẻ"><h2 className="section-title">{revoked ? 'Thời hạn đã cấp' : 'Hiệu lực thẻ'}</h2>
          <div className="mt-5 divide-y divide-border"><ValidityItem kind="pin" status={card.pin_status} expires={card.pin_expires_at} days={card.pin_validity_days} revoked={revoked} />
            <ValidityItem kind="key" status={card.key_status} expires={card.key_expires_at} days={card.key_validity_days} revoked={revoked} /></div>
        </section>
        <section className={`panel !p-5 sm:!p-6 ${revoked ? '!border-rose-200' : ''}`} aria-label="Trạng thái thu hồi">
          <div className="flex items-center gap-2.5"><ShieldOff size={20} aria-hidden="true" className={revoked ? 'text-rose-600' : 'text-text-secondary'} /><h2 className="section-title">Thu hồi thẻ</h2></div>
          <dl className="mt-5 space-y-5 text-sm">
            <div className="flex flex-wrap items-center justify-between gap-3"><dt className="text-text-secondary">Trên hệ thống</dt><dd><StatusBadge status={revoked ? 'REVOKED' : 'NOT_REVOKED'} /></dd></div>
            <div className="flex flex-wrap items-center justify-between gap-3"><dt className="text-text-secondary">Trên thẻ</dt><dd>{revoked ? <StatusBadge status={synced == null ? 'SYNC_PENDING' : 'SYNCED'} /> : <span className="text-text-muted">—</span>}</dd></div>
            {revoked && <div className="space-y-3 border-t border-border pt-4"><div><dt className="mb-1 text-text-secondary">Thời điểm thu hồi</dt><dd><EpochTime seconds={card.revoked_at} /></dd></div>
              {card.revoked_reason && <div><dt className="mb-1 text-text-secondary">Lý do</dt><dd className="break-words">{card.revoked_reason === 'REPLACED' ? 'Đã cấp thẻ thay thế' : card.revoked_reason}</dd></div>}
              {synced != null && <div><dt className="mb-1 text-text-secondary">Đã ghi xuống thẻ</dt><dd><EpochTime seconds={synced} /></dd></div>}</div>}
          </dl>
        </section>
      </div> },
      { id: 'profile', label: 'Hồ sơ & ảnh', content: tab === 'profile' && <section className="panel space-y-5 !p-5 sm:!p-6"><h2 className="section-title">Hồ sơ chủ thẻ</h2><CardProfile card={card} changeId={change} onChangeId={onChange} /></section> },
      { id: 'policy', label: 'Chính sách', content: tab === 'policy' && <div className="space-y-5">
        {canManageCards(user) && <fieldset disabled={revoked || !canWrite} aria-label="Điều chỉnh chính sách thẻ" className="grid min-w-0 items-start gap-5 lg:grid-cols-2 [&_form]:rounded-2xl [&_form]:bg-surface [&_form]:!p-6">
          <AdminForm key={'key-' + card.key_validity_days} title="Chu kỳ khóa ký" submitLabel="Lưu chu kỳ khóa"
            fields={[{ name: 'key_validity_days', label: 'Số ngày hiệu lực khóa', type: 'number', min: 1, max: 365, value: card.key_validity_days }]}
            action={(form) => adminApi.cardPolicy(card.id, 'rotation', Number(form.get('key_validity_days')))} onSaved={refresh} />
          <AdminForm key={'pin-' + card.pin_validity_days} title="Chu kỳ PIN" submitLabel="Lưu chu kỳ PIN"
            fields={[{ name: 'pin_validity_days', label: 'Số ngày hiệu lực PIN', type: 'number', min: 1, max: 365, value: card.pin_validity_days }]}
            action={(form) => adminApi.cardPolicy(card.id, 'pin', Number(form.get('pin_validity_days')))} onSaved={refresh} />
        </fieldset>}
        <section className="panel space-y-5"><h2 className="section-title">Khóa ký đã đăng ký</h2><CardKeys id={card.id} /></section>
      </div> },
      { id: 'recovery', label: 'Quên PIN', content: tab === 'recovery' && canManageCards(user) && <section className="panel mx-auto max-w-4xl !p-5 sm:!p-7"><AdminPinRecovery cardId={card.id} disabled={!canWrite || revoked} /></section> },
      { id: 'unlock', label: 'Mở khóa thẻ', content: tab === 'unlock' && canManageCards(user) && <section className="panel mx-auto max-w-4xl !p-5 sm:!p-7"><AdminPinRecovery key="unlock" cardId={card.id} purpose="PIN_UNLOCK" disabled={!canWrite || revoked} /></section> },
      { id: 'history', label: 'Lịch sử', content: tab === 'history' && <section className="panel space-y-5"><h2 className="section-title">Lịch sử thẻ</h2><CardHistory card={card} user={user} /></section> },
    ]} />
      <ConfirmDialog open={confirming} action="Thu hồi thẻ" confirmLabel="Xác nhận thu hồi"
        subject={card.owner_display_name || card.owner_username}
        consequence="Thẻ sẽ ngừng được chấp nhận trên hệ thống. Hồ sơ và lịch sử vẫn được giữ lại."
        reasonLabel="Lý do" reasonRequired loading={revoke.pending} disabled={!canWrite || revoked}
        error={reasonError} errorDetails={revoke.error ? <ErrorBanner error={revoke.error} /> : null}
        onClose={() => setConfirming(false)} onConfirm={(reason) => {
          if (!reason) { setReasonError('Nhập lý do.'); return }
          setReasonError('')
          void revoke.run(() => adminApi.revokeCard(card.id, reason), () => { setConfirming(false); refresh(); onTab('info') })
        }} />
  </section>
}

function ValidityItem({ kind, status, expires, days, revoked }: { kind: 'pin' | 'key'; status: CardRecord['pin_status']; expires: number; days: number; revoked: boolean }) {
  const Icon = kind === 'pin' ? KeyRound : ShieldCheck
  return <div className="flex items-start gap-3 py-5 first:pt-0 last:pb-0">
    <span className={`grid size-10 shrink-0 place-items-center rounded-xl ${kind === 'pin' ? 'bg-blue-50 text-blue-700' : 'bg-primary-soft text-primary-hover'}`}><Icon size={20} aria-hidden="true" /></span>
    <div className="min-w-0 flex-1 space-y-2"><div className="flex flex-wrap items-center justify-between gap-2"><h3 className="font-semibold">{kind === 'pin' ? 'Mã PIN' : 'Khóa ký'}</h3>
      <StatusBadge status={revoked ? 'REVOKED' : status} label={revoked ? 'Ngừng sử dụng' : undefined} /></div>
      <p className="flex items-start gap-2 text-sm"><CalendarClock size={16} aria-hidden="true" className="mt-0.5 shrink-0 text-text-muted" /><EpochTime seconds={expires} /></p>
      <p className="text-xs text-text-secondary">Chu kỳ {days} ngày</p></div>
  </div>
}

function CardKeys({ id }: { id: string }) {
  const keys = useQuery({ queryKey: ['admin-card-keys', id], queryFn: ({ signal }) => adminApi.keys(id, signal) })
  return <QueryView query={keys}>{(items) => items.length ? <ReadTable label="Public key theo phiên bản"
    headings={['Phiên bản', 'Fingerprint', 'Public key', 'Bắt đầu', 'Hết hạn']}>
    {items.map((item) => <tr key={item.key_version}>
      <td>{item.key_version}</td><td><HashText hash={item.fingerprint} label="fingerprint" /></td>
      <td><HashText hash={item.public_key_hex} label="public key" /></td>
      <td><EpochTime seconds={item.valid_from} /></td><td><EpochTime seconds={item.expires_at} /></td>
    </tr>)}
  </ReadTable> : <p>Chưa có khóa công khai.</p>}</QueryView>
}

function CardHistory({ card, user }: { card: CardRecord; user: Me }) {
  const allowed = canReadAudit(user)
  const audit = useQuery({ queryKey: ['card-history', card.id], enabled: allowed,
    queryFn: async ({ signal }) => (await adminApi.audit(500, signal)).filter((event) => event.entity_type === 'card' && event.entity_id === card.id) })
  return allowed ? <QueryView query={audit}>{(items) => <DataTable label="Lịch sử thẻ" rows={items}
    rowKey={(event) => event.id} emptyMessage="Chưa có sự kiện cho thẻ trong 500 sự kiện gần nhất."
    columns={[
      { id: 'time', label: 'Thời điểm', render: (event) => <EpochTime seconds={event.created_at} /> },
      { id: 'actor', label: 'Người thực hiện', render: (event) => event.actor },
      { id: 'action', label: 'Thao tác', render: (event) => event.action },
    ]} />}</QueryView> : <p>Cần quyền đọc nhật ký để xem lịch sử thẻ.</p>
}
