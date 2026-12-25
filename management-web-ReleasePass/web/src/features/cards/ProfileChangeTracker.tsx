import type { ProfileChange } from '@/api/endpoints/cards'
import { CopyField, EpochTime, QueryView, StatusBadge } from '@/components/ReadUI'
import { Button } from '@/components/ui/Button'
import { changeLabels, useProfileChange } from './profile-change-query'
import { profileKeys, profileLabels } from './profile-fields'

export function ProfileChangeTracker({ initial, onDone }: { initial: ProfileChange; onDone?: () => void }) {
  const change = useProfileChange(initial.id, initial)
  const consentUrl = new URL('/my-card/profile', window.location.origin)
  consentUrl.searchParams.set('change', initial.id)
  return <QueryView query={change}>{(current) => <section className="space-y-3" aria-label="Phiên sửa hồ sơ">
    <h3 className="section-title">Cập nhật hồ sơ</h3>
    <div aria-live="polite" aria-atomic="true"><StatusBadge status={current.status} label={changeLabels[current.status]} /></div>
    {current.fields && <dl className="grid gap-3 sm:grid-cols-2">{profileKeys.map((key) =>
      <div key={key}><dt className="text-sm text-text-secondary">{profileLabels[key]}</dt><dd className="break-words">{current.fields?.[key] || 'Chưa cập nhật'}</dd></div>)}</dl>}
    {current.status === 'PENDING' ? <>
      <p role="status" className="rounded-xl bg-surface-subtle p-4 text-sm">Đã gửi cập nhật. Chủ thẻ vào Thẻ của tôi → Hồ sơ để xác nhận PIN và ghi lên thẻ.</p>
      <p>Hạn xác nhận <EpochTime seconds={current.expires_at} /> <CopyField value={consentUrl.href} label="liên kết xác nhận hồ sơ" /></p>
      <Button variant="secondary" onClick={() => void change.refetch()}>Kiểm tra trạng thái</Button>
    </> : onDone && <Button variant="secondary" onClick={onDone}>Về hồ sơ hiện tại</Button>}
  </section>}</QueryView>
}
