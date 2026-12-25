import { ValidatedForm } from '@/components/ValidatedForm'
import { useEffect, useId, useRef, useState, type ReactNode } from 'react'
import { MessageSquareText, X } from 'lucide-react'

export function ReasonDialog({ title, confirmLabel, pending, disabled, children, onClose, onSubmit }: {
  title: string; confirmLabel: string; pending: boolean; disabled?: boolean; children?: ReactNode
  onClose: () => void; onSubmit: (reason: string) => void
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const reasonField = useRef<HTMLTextAreaElement>(null)
  const id = useId()
  const [reason, setReason] = useState('')
  const [invalid, setInvalid] = useState(false)

  useEffect(() => {
    const previous = document.activeElement instanceof HTMLElement ? document.activeElement : null
    const element = dialog.current
    element?.showModal()
    reasonField.current?.focus()
    return () => {
      element?.close()
      if (previous?.isConnected) previous.focus()
    }
  }, [])

  return <dialog ref={dialog} aria-labelledby={id + 'title'} onCancel={(event) => {
    event.preventDefault()
    if (!pending) onClose()
  }} className="m-auto max-h-[calc(100dvh-2rem)] w-[min(30rem,calc(100%-2rem))] overflow-y-auto rounded-2xl border border-border bg-card p-0 shadow-xl backdrop:bg-slate-950/40">
    <ValidatedForm noValidate onSubmit={(event) => {
      event.preventDefault()
      if (pending || disabled) return
      if (!reason.trim()) { setInvalid(true); reasonField.current?.focus(); return }
      onSubmit(reason.trim())
    }}>
      <div className="flex items-center gap-3 border-b border-border px-5 py-4 sm:px-6">
        <span className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-destructive/10 text-destructive"><MessageSquareText size={20} aria-hidden="true" /></span>
        <h2 id={id + 'title'} className="flex-1 text-lg font-semibold">{title}</h2>
        <button type="button" className="flex size-10 shrink-0 items-center justify-center rounded-lg text-muted-foreground hover:bg-secondary" aria-label="Đóng hộp thoại" disabled={pending} onClick={onClose}><X size={20} aria-hidden="true" /></button>
      </div>
      <div className="space-y-4 px-5 py-5 sm:px-6">
        <div>
        <label htmlFor={id + 'reason'} className="block text-sm font-medium">Lý do</label>
        <textarea ref={reasonField} id={id + 'reason'} className="mt-2 min-h-32 w-full resize-y rounded-xl border border-input bg-card px-3 py-3 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          name="reason" maxLength={4096} rows={3} required disabled={pending} aria-invalid={invalid} aria-describedby={invalid ? id + 'error' : undefined}
          value={reason} onChange={(event) => { setReason(event.target.value); setInvalid(false) }} />
        {invalid && <p role="alert" id={id + 'error'} className="mt-2 text-sm text-destructive">Nhập lý do.</p>}
        </div>
      {children}
      </div>
      <div className="flex flex-wrap justify-end gap-2 border-t border-border bg-surface-subtle/60 px-5 py-4 sm:px-6">
        <button type="button" className="read-button" disabled={pending} onClick={onClose}>Hủy</button>
        <button type="submit" className="read-button border-destructive bg-destructive text-white enabled:hover:bg-destructive/90 disabled:border-transparent disabled:bg-disabled-background disabled:text-disabled-text" disabled={pending || disabled}>{pending ? 'Đang gửi…' : confirmLabel}</button>
      </div>
    </ValidatedForm>
  </dialog>
}
