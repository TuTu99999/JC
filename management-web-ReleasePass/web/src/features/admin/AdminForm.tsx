import { ValidatedForm } from '@/components/ValidatedForm'
import { useAdminAction } from './useAdminAction'
import { useEffect, useId, useRef, useState } from 'react'
import { Button } from '@/components/ui/Button'
import { Field as InputField } from '@/components/ui/Field'
import { InlineFeedback } from '@/components/ui/InlineFeedback'
import { ApiError } from '@/api/client'
import { createJsonMutationIntent, type MutationIntent } from '@/api/idempotency'
import { useSession } from '@/auth/session-context'
import { MutationFeedback } from '@/features/developer/MutationFeedback'
import { useIdempotentMutation } from '@/features/developer/useIdempotentMutation'

type Field = {
  name: string; label: string; type?: string; value?: string | number
  pattern?: string; min?: number; max?: number; help?: string; maxLength?: number
  options?: { value: string; label: string }[]
}
type Props<T> = {
  title: string; submitLabel: string; fields: Field[]; onSaved?: (result: T) => void; confirm?: (data: FormData) => string
  action: (fields: FormData) => Promise<T>
}

export function AdminForm<T>({ title, submitLabel, fields, action, onSaved, confirm }: Props<T>) {
  const mutation = useAdminAction()
  const [review, setReview] = useState<FormData>()
  return <AdminFields title={title} submitLabel={submitLabel} fields={fields} {...mutation}
    review={review && confirm?.(review)} cancelReview={() => setReview(undefined)} onSubmit={(form) => {
    const data = review ?? new FormData(form)
    if (confirm && !review) {
      setReview(data)
      return
    }
    setReview(undefined)
    // Keep passwords in the submission scope and clear the input before sending.
    for (const input of form.querySelectorAll<HTMLInputElement>('input[type=password]')) input.value = ''
    void mutation.run(async () => { const result = await action(data); form.reset(); onSaved?.(result) })
  }} />
}

export function KeyedAdminForm<T>({ title, submitLabel, fields, action, onSaved, successMessage, serialize = Object.fromEntries }: {
  title: string; submitLabel: string; fields: Field[]
  action: (intent: MutationIntent) => Promise<T>; onSaved: (result: T) => void; successMessage?: string; serialize?: (data: FormData) => unknown
}) {
  const form = useRef<HTMLFormElement>()
  const [success, setSuccess] = useState(false)
  const mutation = useIdempotentMutation<T>((result) => { form.current?.reset(); setSuccess(true); onSaved(result) })
  return <AdminFields title={title} submitLabel={submitLabel} fields={fields} {...mutation} success={success} successMessage={successMessage}
    onSubmit={(element) => {
      form.current = element
      mutation.run(createJsonMutationIntent(serialize(new FormData(element))), action)
    }} />
}

function AdminFields({ title, submitLabel, fields, pending, error, success, successMessage = 'Đã lưu thành công.', review, cancelReview, canRetry = false, retry = () => {}, onSubmit }: {
  title: string; submitLabel: string; fields: Field[]; pending: boolean; error: unknown; success?: boolean; successMessage?: string; review?: string; cancelReview?: () => void
  canRetry?: boolean; retry?: () => void; onSubmit: (element: HTMLFormElement) => void
}) {
  const { maintenance } = useSession()
  const id = useId()
  const form = useRef<HTMLFormElement>(null)
  useEffect(() => {
    if (error) form.current?.querySelector<HTMLElement>('[aria-invalid=true]')?.focus()
  }, [error])
  return <ValidatedForm error={error} ref={form} className="space-y-3 rounded-lg border border-border p-4" aria-labelledby={id} onSubmit={(event) => {
    event.preventDefault()
    if (!maintenance && !pending && !canRetry) onSubmit(event.currentTarget)
  }}>
    <h3 id={id} className="font-semibold">{title}</h3>
    <fieldset disabled={pending || !!maintenance || canRetry || !!review} className="grid gap-3 sm:grid-cols-2">
      {fields.map((field) => {
        const message = error instanceof ApiError ? error.fieldErrors.find((issue) => issue.field === field.name)?.message : undefined
        return <InputField key={field.name} label={field.label} description={field.help} error={message}>
          {(control) => {
            const inputProps = { ...control, name: field.name, required: true, className: 'read-select', defaultValue: field.value ?? '' }
            return field.options
            ? <select {...inputProps}><option value="">Chọn một mục</option>{field.options.map((item) =>
              <option key={item.value} value={item.value}>{item.label}</option>)}</select>
            : <input {...inputProps} type={field.type ?? 'text'} pattern={field.pattern} min={field.min} max={field.max} maxLength={field.maxLength ?? (field.type === 'password' ? 1024 : 128)}
              autoComplete={field.type === 'password' ? 'new-password' : undefined} />
          }}
        </InputField>
      })}
    </fieldset>
    {review && <p role="status">{review}</p>}
    <Button type="submit" loading={pending} loadingLabel="Đang lưu…" disabled={!!maintenance || canRetry}>
      {review ? 'Xác nhận' : submitLabel}
    </Button>
    {review && <Button variant="secondary" onClick={cancelReview}>Hủy</Button>}
    {success && !pending && !error && !review && <InlineFeedback state="success">{successMessage}</InlineFeedback>}
    <MutationFeedback error={error} canRetry={canRetry} retry={retry} disabled={!!maintenance} />
  </ValidatedForm>
}
