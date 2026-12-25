import { ValidatedForm } from '@/components/ValidatedForm'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Check, KeyRound, LockKeyhole } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { apiJson } from '@/api/client'
import { createJsonMutationIntent, mutationOptions } from '@/api/idempotency'
import { BridgeFrame } from '@/bridge/BridgeFrame'
import { Button } from '@/components/ui/Button'
import { ErrorBanner } from '@/components/ErrorBanner'
import { EpochTime } from '@/components/ReadUI'
import { InlineFeedback } from '@/components/ui/InlineFeedback'
import { StatusBadge } from '@/components/ui/StatusBadge'
import { useIdempotentMutation } from '@/features/developer/useIdempotentMutation'
import { MutationFeedback } from '@/features/developer/MutationFeedback'
import type { components } from '@/types/generated/api'
import { pinAssistance, type PinPurpose } from './pin-assistance'

type Row = components['schemas']['RequestView']
type Page = components['schemas']['RequestPage']
type Operation = components['schemas']['RecoveryView']
const labels: Record<string, string> = { PENDING: 'Chờ Admin duyệt', APPROVED: 'Đã duyệt', ISSUED: 'Đang thực hiện', COMPLETED: 'Hoàn tất', REJECTED: 'Đã từ chối', EXPIRED: 'Hết hạn' }

export function PinRecovery({ cardId, admin = false, disabled = false, purpose = 'PIN_RESET' }: {
  cardId: string; admin?: boolean; disabled?: boolean; purpose?: PinPurpose
}) {
  const cache = useQueryClient()
  const config = pinAssistance[purpose]
  const Icon = purpose === 'PIN_RESET' ? KeyRound : LockKeyhole
  const [page, setPage] = useState(0)
  const [operation, setOperation] = useState<Operation>()
  const [done, setDone] = useState(false)
  const [notice, setNotice] = useState('')
  const capability = useQuery({ queryKey: ['recovery-capability', cardId],
    queryFn: ({ signal }) => apiJson<{ supported: boolean; unlock_supported?: boolean }>(`/oracle/cards/${cardId}/recovery-capability`, { signal }) })
  const supported = purpose === 'PIN_UNLOCK' ? capability.data?.unlock_supported === true : capability.data?.supported === true
  const list = useQuery({ queryKey: ['pin-recovery', cardId, purpose, page], enabled: supported,
    queryFn: ({ signal }) => apiJson<Page>(`/oracle/pin-recovery-requests?card_id=${cardId}&purpose=${purpose}&offset=${page * 10}`, { signal }),
    refetchInterval: 10_000, refetchIntervalInBackground: false })
  function refresh() {
    for (const key of [['pin-recovery', cardId], ['notifications'], ['admin-overview']]) void cache.invalidateQueries({ queryKey: key })
  }
  const request = useIdempotentMutation<Row>(refresh)
  const decision = useIdempotentMutation<Row>(refresh)
  const open = useIdempotentMutation<Operation>(setOperation)
  const rows = (list.data?.items ?? []).filter((item) => (item.purpose ?? 'PIN_RESET') === purpose)
  const active = rows.find((item) => ['PENDING', 'APPROVED', 'ISSUED'].includes(item.status))
  const other = list.data?.active_purpose && list.data.active_purpose !== purpose ? list.data.active_purpose : undefined
  const pending = request.pending || decision.pending || open.pending || disabled
  const step = done ? 3 : operation || active && ['APPROVED', 'ISSUED'].includes(active.status) ? 2 : active ? 1 : 0
  return <section aria-label={admin ? config.adminTitle : config.title} className="space-y-5">
    <header className="flex items-start gap-3">
      <span className={`grid size-11 shrink-0 place-items-center rounded-xl ${purpose === 'PIN_RESET' ? 'bg-blue-50 text-blue-700' : 'bg-amber-50 text-amber-700'}`}><Icon size={23} aria-hidden="true" /></span>
      <div><h2 className="section-title">{admin ? config.adminTitle : config.title}</h2><p className="mt-1 text-sm text-text-secondary">{config.description}</p></div>
    </header>
    {!admin && <ol aria-label="Các bước xử lý" className="grid grid-cols-3 gap-2 rounded-xl bg-surface-subtle p-3">
      {['Gửi yêu cầu', 'Admin duyệt', purpose === 'PIN_RESET' ? 'Đặt PIN mới' : 'Mở khóa thẻ'].map((label, index) =>
        <li key={label} aria-current={index === step ? 'step' : undefined} className={`flex flex-col items-center gap-2 text-center text-xs ${index <= step ? 'font-semibold text-primary-hover' : 'text-text-muted'}`}>
          <span className={`grid size-7 place-items-center rounded-full ${index <= step ? 'bg-primary text-white' : 'border border-border bg-surface'}`}>{index < step ? <Check size={15} aria-hidden="true" /> : index + 1}</span>{label}
        </li>)}
    </ol>}
    {capability.isPending && <p role="status">Đang kiểm tra thẻ…</p>}
    {capability.error && <ErrorBanner error={capability.error} />}
    {capability.isSuccess && !supported && <InlineFeedback state="info">{purpose === 'PIN_UNLOCK'
      ? 'Thẻ này chưa hỗ trợ mở khóa giữ nguyên PIN. Dữ liệu thẻ vẫn được giữ nguyên.'
      : 'Thẻ này chưa thiết lập đường khôi phục PIN. Dữ liệu thẻ vẫn được giữ nguyên.'}</InlineFeedback>}
    {done && <InlineFeedback state="success">{config.success}</InlineFeedback>}
    {notice && <InlineFeedback state="warning">{notice}</InlineFeedback>}
    {list.error && <ErrorBanner error={list.error} />}
    {admin && list.isSuccess && rows.length === 0 && <p className="rounded-xl border border-dashed border-border p-6 text-center text-sm text-text-secondary">Chưa có yêu cầu.</p>}
    {!admin && other && <InlineFeedback state="info">Bạn đang có yêu cầu {pinAssistance[other].title.toLocaleLowerCase('vi')}. <Link className="read-link" to={pinAssistance[other].path}>Xem yêu cầu đang xử lý</Link></InlineFeedback>}
    {!admin && supported && !active && !operation && !done && !other && <ValidatedForm error={request.error || decision.error || open.error} aria-label={config.request} className="space-y-4" onSubmit={(event) => {
      event.preventDefault(); setNotice('')
      const reason = String(new FormData(event.currentTarget).get('reason')).trim()
      request.run(createJsonMutationIntent({ reason, purpose }), (intent) => apiJson<Row>(`/oracle/cards/${cardId}/pin-recovery-requests`, { method: 'POST', ...mutationOptions(intent) }))
    }}>
      <label className="block space-y-2 text-sm font-medium">Lý do yêu cầu<textarea name="reason" required minLength={3} maxLength={500} rows={3} className="read-select resize-y" disabled={pending || request.canRetry} /></label>
      <Button type="submit" className="w-full sm:w-auto" disabled={pending || request.canRetry}>{config.request}</Button>
    </ValidatedForm>}
    <MutationFeedback error={request.error || decision.error || open.error} canRetry={request.canRetry || decision.canRetry || open.canRetry} retry={() => {
      if (request.canRetry) request.retry(); else if (decision.canRetry) decision.retry(); else open.retry()
    }} disabled={disabled} />
    {rows.map((item) => <article key={item.id} className="space-y-4 rounded-xl border border-border p-4">
      <div className="flex flex-wrap items-center justify-between gap-2"><span className="text-xs text-text-secondary"><EpochTime seconds={item.created_at} /></span><StatusBadge status={item.status === 'ISSUED' ? 'RECOVERING' : item.status} label={labels[item.status] ?? item.status} /></div>
      <p className="text-sm">{item.reason}</p>
      {admin && <span className={`inline-block rounded-full px-2.5 py-1 text-xs font-semibold ${purpose === 'PIN_UNLOCK' ? 'bg-amber-50 text-amber-800' : 'bg-blue-50 text-blue-800'}`}>{purpose === 'PIN_UNLOCK' ? 'Giữ nguyên PIN cũ' : 'Chủ thẻ tự đặt PIN mới'}</span>}
      {admin && (item.status === 'PENDING' || item.can_renew) && <div className="flex flex-wrap gap-2">{(item.status === 'PENDING' ? [true, false] : [true]).map((approve) => <Button key={String(approve)} variant={approve ? 'primary' : 'secondary'} disabled={pending || decision.canRetry} onClick={() => {
        decision.run(createJsonMutationIntent({ expected_version: item.version, approve }), (intent) => apiJson<Row>(`/oracle/pin-recovery-requests/${item.id}/decision`, { method: 'POST', ...mutationOptions(intent) }))
      }}>{approve ? item.status === 'PENDING' ? config.approve : 'Gia hạn yêu cầu' : 'Từ chối'}</Button>)}</div>}
      {!admin && ['APPROVED', 'ISSUED'].includes(item.status) && !operation && !done && <Button disabled={pending || open.canRetry} onClick={() => {
        open.run(createJsonMutationIntent({}), (intent) => apiJson<Operation>(`/oracle/pin-recovery-requests/${item.id}/open`, { method: 'POST', ...mutationOptions(intent) }))
      }}>{item.status === 'ISSUED' ? config.resume : config.execute}</Button>}
    </article>)}
    {!admin && operation && <BridgeFrame flow={config.flow} operationId={operation.id} compact onStatus={(event) => {
      if (event.status === 'completed') {
        setOperation(undefined); setDone(true); refresh()
        for (const key of ['me', 'cards', 'my-profile']) void cache.invalidateQueries({ queryKey: [key] })
      } else if (event.status === 'failed') {
        setOperation(undefined); setNotice('Chưa hoàn tất thao tác. Kiểm tra yêu cầu và trạng thái thẻ.'); refresh()
      }
    }} reconcile={refresh} />}
    {done && <Link className="read-link inline-block" to="/my-card">Về thẻ của tôi</Link>}
    {!!list.data && (page > 0 || list.data.has_more) && <div className="flex items-center justify-between gap-3"><Button variant="secondary" disabled={!page} onClick={() => setPage(page - 1)}>Trang trước</Button><span>{page + 1}</span><Button variant="secondary" disabled={!list.data.has_more} onClick={() => setPage(page + 1)}>Trang sau</Button></div>}
  </section>
}
