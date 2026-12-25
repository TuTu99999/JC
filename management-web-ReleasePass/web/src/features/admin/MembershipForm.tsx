import { ValidatedForm } from '@/components/ValidatedForm'
import { useEffect, useState } from 'react'
import { Trash2 } from 'lucide-react'
import { adminApi } from '@/api/endpoints/admin'
import { Button } from '@/components/ui/Button'
import { Modal } from '@/components/ui/Modal'
import { ErrorBanner } from '@/components/ErrorBanner'
import { useSession } from '@/auth/session-context'
import type { Role } from '@/types/phase-one'
import { InlineFeedback } from '@/components/ui/InlineFeedback'
import { useAdminAction } from './useAdminAction'

const roles = [{ value: 'DEVELOPER', label: 'Developer' }, { value: 'APPROVER', label: 'Approver' }]
type Option = { value: string; label: string }

export function AssignMembership({ users, project, onSaved, onClose, onBusy }: {
  users: Option[]; project: Option; onClose?: () => void; onBusy?: (busy: boolean) => void
  onSaved: (id: string, userId: string, role: Role) => void
}) {
  const { maintenance } = useSession()
  const mutation = useAdminAction()
  const [accountId, setAccountId] = useState('')
  const [role, setRole] = useState<Role>('DEVELOPER')
  const [review, setReview] = useState(false)
  const account = users.find((item) => item.value === accountId)
  useEffect(() => { onBusy?.(mutation.pending) }, [mutation.pending, onBusy])
  return <ValidatedForm error={mutation.error} aria-label="Gán vai trò" className="space-y-5" onSubmit={(event) => {
    event.preventDefault()
    if (maintenance || mutation.pending || !account) return
    if (!review) { setReview(true); return }
    void mutation.run(() => adminApi.assign(project.value, account.value, role), () => onSaved(project.value, account.value, role))
  }}>
    <fieldset disabled={mutation.pending || !!maintenance || review} className="space-y-4">
      <label className="block space-y-2">Tài khoản<select name="user_id" aria-label="Tài khoản" data-initial-focus className="read-select" value={accountId} required onChange={(event) => setAccountId(event.target.value)}>
        <option value="">Chọn tài khoản</option>{users.map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}
      </select></label>
      <label className="block space-y-2">Vai trò<select name="role" required aria-label="Vai trò" className="read-select" value={role} onChange={(event) => setRole(event.target.value as Role)}>
        {roles.map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}
      </select></label>
    </fieldset>
    {review && <p role="status" className="rounded-control bg-surface-subtle p-3 text-sm">Gán {roles.find((item) => item.value === role)?.label} cho {account?.label} tại {project.label}?</p>}
    {mutation.error != null && <ErrorBanner error={mutation.error} />}
    {mutation.success && <InlineFeedback state="success">Đã lưu thành công.</InlineFeedback>}
    <div className="flex flex-wrap justify-end gap-3 border-t border-border pt-4">
      <Button variant="secondary" disabled={mutation.pending} onClick={() => { if (onClose) onClose(); else setReview(false) }}>Hủy</Button>
      <Button type="submit" loading={mutation.pending} disabled={!!maintenance || !account}>{review ? 'Xác nhận' : 'Gán vai trò'}</Button>
    </div>
  </ValidatedForm>
}

export function RemoveMembership({ projectId, projectName, account, role, onSaved }: {
  projectId: string; projectName: string; account: Option; role: Role; onSaved: () => void
}) {
  const [open, setOpen] = useState(false)
  const mutation = useAdminAction()
  const { maintenance } = useSession()
  const close = () => { if (!mutation.pending) setOpen(false) }
  return <>
    <Button variant="secondary" className="!border-rose-200 !text-rose-700 hover:!bg-rose-50" aria-label={`Gỡ ${role} của ${account.label}`} disabled={!!maintenance} onClick={() => setOpen(true)}>
      <Trash2 size={17} aria-hidden="true" />Gỡ
    </Button>
    <Modal open={open} onClose={close} title="Gỡ vai trò"
      description={`Gỡ ${roles.find(({ value }) => value === role)?.label} của ${account.label} tại ${projectName}?`}>
      <div className="flex justify-end gap-3">
        <Button variant="secondary" data-initial-focus disabled={mutation.pending} onClick={close}>Hủy</Button>
        <Button variant="danger" loading={mutation.pending} disabled={!!maintenance}
          onClick={() => void mutation.run(() => adminApi.remove(projectId, account.value, role), () => {
            setOpen(false)
            onSaved()
          })}>Xác nhận gỡ</Button>
      </div>
      {mutation.error ? <ErrorBanner error={mutation.error} /> : null}
    </Modal>
  </>
}
