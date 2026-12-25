import { ValidatedForm } from '@/components/ValidatedForm'
import { useEffect, useState } from 'react'
import { KeyRound, Trash2, X } from 'lucide-react'
import { adminApi } from '@/api/endpoints/admin'
import { createJsonMutationIntent } from '@/api/idempotency'
import { useSession } from '@/auth/session-context'
import { Button } from '@/components/ui/Button'
import { Modal } from '@/components/ui/Modal'
import { MutationFeedback } from '@/features/developer/MutationFeedback'
import { useIdempotentMutation } from '@/features/developer/useIdempotentMutation'
import type { User } from '@/types/admin'

export function AccountRecoveryDialog({ mode, item, onClose, onSaved }: {
  mode: 'password' | 'archive'; item: User; onClose: () => void; onSaved: () => void
}) {
  const [busy, setBusy] = useState(false)
  const password = mode === 'password'
  const Icon = password ? KeyRound : Trash2
  return <Modal open onClose={() => { if (!busy) onClose() }}
    title={password ? `Đặt lại mật khẩu · ${item.username}` : `Xóa tài khoản · ${item.username}`}
    headerAction={<Button variant="ghost" className="shrink-0 !px-0" aria-label="Đóng" disabled={busy} onClick={onClose}><X size={20} aria-hidden="true" /></Button>}>
    <div className="flex items-start gap-3 rounded-control bg-surface-subtle p-4">
      <span className={`flex size-10 shrink-0 items-center justify-center rounded-full ${password ? 'bg-blue-50 text-blue-700' : 'bg-rose-50 text-rose-700'}`}><Icon size={20} aria-hidden="true" /></span>
      <p className="text-sm leading-relaxed text-text-secondary">{password
        ? 'Mật khẩu mới sẽ thay thế mật khẩu hiện tại và kết thúc các phiên đăng nhập cũ.'
        : 'Tài khoản sẽ ngừng sử dụng. Phiên đăng nhập và thẻ bị thu hồi; lịch sử được giữ lại.'}</p>
    </div>
    <RecoveryForm mode={mode} item={item} onSaved={onSaved} onBusy={setBusy} onClose={onClose} />
  </Modal>
}

function RecoveryForm({ mode, item, onSaved, onBusy, onClose }: { mode: 'password' | 'archive'; item: User; onSaved: () => void; onBusy: (busy: boolean) => void; onClose: () => void }) {
  const { maintenance } = useSession()
  const mutation = useIdempotentMutation<void>(onSaved)
  useEffect(() => { onBusy(mutation.pending) }, [mutation.pending, onBusy])
  const password = mode === 'password'
  return <ValidatedForm error={mutation.error} className="space-y-4" onSubmit={(event) => {
    event.preventDefault()
    if (maintenance || mutation.pending || mutation.canRetry) return
    const form = event.currentTarget
    const fields = new FormData(form)
    const next = String(fields.get('new_password') ?? '')
    const intent = createJsonMutationIntent({ ...(password ? { new_password: next } : { username: item.username }), reason: String(fields.get('reason')).trim() })
    for (const input of form.querySelectorAll<HTMLInputElement>('input[type=password]')) input.value = ''
    mutation.run(intent, (operation) => password ? adminApi.resetPassword(item.id, operation) : adminApi.archiveUser(item.id, operation))
  }}>
    <fieldset disabled={mutation.pending || !!maintenance || mutation.canRetry} className="space-y-4">
      {password ? <>
        <label className="block space-y-1">Mật khẩu mới<input className="read-select" name="new_password" type="password" autoComplete="new-password" minLength={10} maxLength={1024} required /></label>
        <label className="block space-y-1">Nhập lại mật khẩu mới<input className="read-select" name="confirmation" type="password" autoComplete="new-password" minLength={10} maxLength={1024} required /></label>
      </> : <label className="block space-y-1">Nhập tên tài khoản để xác nhận<input className="read-select" name="username" data-expected={item.username} maxLength={128} autoComplete="off" required /></label>}
      <label className="block space-y-1">Lý do<textarea className="read-select py-2" name="reason" rows={3} minLength={3} maxLength={500} required /></label>
    </fieldset>
    <MutationFeedback error={mutation.error} canRetry={mutation.canRetry} retry={mutation.retry} disabled={!!maintenance} />
    <div className="flex flex-wrap justify-end gap-3 border-t border-border pt-4">
      <Button variant="secondary" data-initial-focus disabled={mutation.pending} onClick={onClose}>Hủy</Button>
      <Button type="submit" variant={password ? 'primary' : 'danger'} loading={mutation.pending} disabled={!!maintenance || mutation.canRetry}>
        {password ? 'Xác nhận đặt lại mật khẩu' : 'Xác nhận xóa tài khoản'}
      </Button>
    </div>
  </ValidatedForm>
}
