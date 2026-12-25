import { ValidatedForm } from '@/components/ValidatedForm'
import { Button } from './Button'
import { Field } from './Field'
import { InlineFeedback } from './InlineFeedback'
import { Modal } from './Modal'

export function ConfirmDialog({ open, onClose, onConfirm, action, subject, consequence, reasonLabel, loading, error, disabled,
  variant = 'danger', confirmLabel = action, reasonRequired, errorDetails }: {
  open: boolean; onClose: () => void; onConfirm: (reason: string) => void
  action: string; subject: string; consequence: string; reasonLabel?: string; loading?: boolean; error?: string
  disabled?: boolean; variant?: 'danger' | 'primary'
  confirmLabel?: string; reasonRequired?: boolean; errorDetails?: React.ReactNode
}) {
  function close() {
    if (loading) return
    onClose()
  }
  return <Modal open={open} onClose={close} title={action}
    description={<><p className="font-semibold">{subject}</p><p className="mt-1">{consequence}</p></>}>
    <ValidatedForm className="space-y-4" onSubmit={(event) => {
      event.preventDefault()
      if (!loading && !disabled) onConfirm(String(new FormData(event.currentTarget).get('reason') ?? '').trim())
    }}>
      {reasonLabel && <Field label={reasonLabel} description={reasonRequired ? undefined : 'Không bắt buộc'}>
        {(props) => <textarea {...props} className="read-select py-2" name="reason" required={reasonRequired} maxLength={4096} disabled={loading} />}
      </Field>}
      <InlineFeedback state="error">{error}</InlineFeedback>
      {errorDetails}
      <div className="flex flex-wrap justify-end gap-2">
        <Button variant="secondary" data-initial-focus disabled={loading} onClick={close}>Hủy</Button>
        <Button type="submit" variant={variant} loading={loading} disabled={disabled}>{confirmLabel}</Button>
      </div>
    </ValidatedForm>
  </Modal>
}
