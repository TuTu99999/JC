import { ValidatedForm } from '@/components/ValidatedForm'
import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Eye, EyeOff } from 'lucide-react'
import { useOutletContext } from 'react-router-dom'
import { apiRequest, ApiError } from '@/api/client'
import { createJsonMutationIntent, mutationOptions, type MutationIntent } from '@/api/idempotency'
import { ErrorBanner } from '@/components/ErrorBanner'
import { Button } from '@/components/ui/Button'
import { ErrorDetails } from '@/components/ui/ErrorDetails'
import { Field } from '@/components/ui/Field'
import { InlineFeedback } from '@/components/ui/InlineFeedback'
import type { Workspace } from '@/components/WorkspaceLayout'
import type { components } from '@/types/generated/api'

export function ChangePasswordPage() {
  const { readOnly } = useOutletContext<Workspace>()
  return <div className="flex min-h-[calc(100dvh-8.5rem)] items-center justify-center">
    <div className="w-full max-w-xl space-y-6">
      <header className="text-center"><h1 className="text-page font-bold">Đổi mật khẩu</h1></header>
      <section className="panel" aria-label="Đổi mật khẩu"><PasswordForm readOnly={!!readOnly} /></section>
    </div>
  </div>
}

export function PasswordForm({ readOnly }: { readOnly: boolean }) {
  const [visible, setVisible] = useState<string>()
  useEffect(() => {
    if (!visible) return
    const timer = window.setTimeout(() => setVisible(undefined), 10_000)
    return () => window.clearTimeout(timer)
  }, [visible])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<unknown>()
  const [saved, setSaved] = useState(false)
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({})
  const intent = useRef<MutationIntent>()
  const submitting = useRef(false)

  async function changePassword(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (readOnly || submitting.current) return
    const form = event.currentTarget
    const data = new FormData(form)
    const body: components['schemas']['PasswordChange'] = {
      current_password: String(data.get('current_password') ?? ''),
      new_password: String(data.get('new_password') ?? ''),
    }
    const validation: Record<string, string> | undefined = body.new_password === body.current_password
      ? { new_password: 'Mật khẩu mới phải khác mật khẩu hiện tại.' }
      : body.new_password !== data.get('confirm_password')
        ? { confirm_password: 'Mật khẩu xác nhận không khớp.' } : undefined
    if (validation) {
      setFieldErrors(validation)
      const input = form.elements.namedItem(Object.keys(validation)[0])
      if (input instanceof HTMLInputElement) input.focus()
      return
    }
    setVisible(undefined)
    submitting.current = true
    setLoading(true)
    setError(undefined)
    setFieldErrors({})
    setSaved(false)
    const pending = intent.current ??= createJsonMutationIntent(body)
    try {
      await apiRequest('/auth/change-password', { method: 'POST', ...mutationOptions(pending) })
      intent.current = undefined
      form.reset()
      setSaved(true)
    } catch (failure) {
      setError(failure)
      if (failure instanceof ApiError) {
        const errors = Object.fromEntries(failure.fieldErrors.map(({ field, message }) => [field, message]))
        if (failure.code === 'PASSWORD_INVALID') {
          errors.current_password = 'Mật khẩu hiện tại không đúng.'
        }
        setFieldErrors(errors)
        if (failure.status >= 400 && failure.status < 500 && failure.code !== 'IDEMPOTENCY_IN_PROGRESS') intent.current = undefined
        const firstInvalid = Object.keys(errors)[0]
        if (firstInvalid) requestAnimationFrame(() => {
          const input = form.elements.namedItem(firstInvalid)
          if (input instanceof HTMLInputElement) input.focus()
        })
      }
    } finally {
      submitting.current = false
      setLoading(false)
    }
  }

  return <ValidatedForm error={error} className="space-y-3" onChange={() => { intent.current = undefined; setSaved(false); setError(undefined); setFieldErrors({}) }}
    onSubmit={(event) => void changePassword(event)}>
    <fieldset disabled={loading || readOnly} className="min-w-0 space-y-3">
      {([
        ['current_password', 'Mật khẩu hiện tại', 'current-password'],
        ['new_password', 'Mật khẩu mới', 'new-password'],
        ['confirm_password', 'Xác nhận mật khẩu mới', 'new-password'],
      ] as const).map(([name, label, autoComplete]) => <Field key={name} label={label} error={fieldErrors[name]}>
        {(props) => <div className="flex flex-wrap gap-2">
          <input {...props} className="read-select min-w-0 flex-1" type={visible === name ? 'text' : 'password'}
            name={name} required autoComplete={autoComplete} maxLength={1024}
            minLength={name === 'new_password' ? 10 : undefined} />
          <Button variant="secondary" className="!w-11 shrink-0 !px-0" aria-label={(visible === name ? 'Ẩn ' : 'Hiện ') + label.toLowerCase()}
            aria-pressed={visible === name} title={visible === name ? 'Ẩn mật khẩu' : 'Hiện mật khẩu'}
            onBlur={() => setVisible(undefined)}
            onClick={() => setVisible(visible === name ? undefined : name)}>
            {visible === name ? <EyeOff size={20} aria-hidden="true" /> : <Eye size={20} aria-hidden="true" />}
          </Button>
        </div>}
      </Field>)}
    </fieldset>
    {error instanceof ApiError && error.code === 'PASSWORD_INVALID'
      ? <ErrorDetails code={error.code} correlationId={error.correlationId} />
      : error != null && <ErrorBanner error={error} />}
    <InlineFeedback state="success">{saved && 'Đã đổi mật khẩu tài khoản. Các phiên khác đã bị đăng xuất.'}</InlineFeedback>
    <InlineFeedback state="warning">{readOnly && 'Dịch vụ đang ở chế độ chỉ xem.'}</InlineFeedback>
    <Button type="submit" disabled={readOnly} loading={loading} loadingLabel="Đang đổi mật khẩu…">Lưu mật khẩu</Button>
  </ValidatedForm>
}
