import { ValidatedForm } from '@/components/ValidatedForm'
import { useEffect, useRef, useState } from 'react'
import { CheckCircle2, Eye, EyeOff, X } from 'lucide-react'
import { Link } from 'react-router-dom'
import { adminApi } from '@/api/endpoints/admin'
import { ApiError } from '@/api/client'
import { useSession } from '@/auth/session-context'
import { ErrorBanner } from '@/components/ErrorBanner'
import { Button } from '@/components/ui/Button'
import { Field } from '@/components/ui/Field'
import { Modal } from '@/components/ui/Modal'
import type { User } from '@/types/admin'
import { useAdminAction } from './useAdminAction'

export function CreateAccountDialog({ onClose, onCreated }: { onClose: () => void; onCreated: () => void }) {
  const { maintenance } = useSession()
  const mutation = useAdminAction()
  const [created, setCreated] = useState<User>()
  const [visible, setVisible] = useState<string>()
  const [validation, setValidation] = useState<Record<string, string>>({})
  const form = useRef<HTMLFormElement>(null)
  useEffect(() => {
    if (!visible) return
    const timer = window.setTimeout(() => setVisible(undefined), 10000)
    return () => window.clearTimeout(timer)
  }, [visible])
  useEffect(() => {
    if (mutation.error) form.current?.querySelector<HTMLElement>('[aria-invalid=true]')?.focus()
  }, [mutation.error])
  const close = () => { if (!mutation.pending) onClose() }
  return <Modal open onClose={close} title="Tạo tài khoản" className="!inset-auto !left-1/2 !top-1/2 !m-0 w-[min(32rem,calc(100%-2rem))] -translate-x-1/2 -translate-y-1/2 !p-6 sm:!p-8"
    headerAction={<Button variant="ghost" className="-mr-2 shrink-0 !px-2" aria-label="Đóng" disabled={mutation.pending} onClick={close}><X size={22} aria-hidden="true" /></Button>}>
    {created ? <div className="space-y-6 pt-2">
      <p role="status" className="flex items-center gap-3 font-medium"><CheckCircle2 className="shrink-0 text-success" size={24} aria-hidden="true" />Đã tạo tài khoản {created.username}.</p>
      <div className="flex flex-wrap justify-end gap-3"><Button variant="secondary" onClick={close}>Đóng</Button>
        <Link className="ui-button bg-primary text-white hover:bg-primary-hover" to={`/admin/users/${created.id}`}>Xem tài khoản</Link></div>
    </div> : <ValidatedForm error={mutation.error} ref={form} aria-label="Tạo tài khoản" className="space-y-5 pt-2" onChange={() => setValidation({})}
      onSubmit={(event) => {
        event.preventDefault()
        if (mutation.pending || maintenance) return
        const element = event.currentTarget
        const data = new FormData(element)
        const username = String(data.get('username') ?? '').trim()
        const password = String(data.get('password') ?? '')
        if (!username) {
          setValidation({ username: 'Nhập tên đăng nhập.' })
          const input = element.elements.namedItem('username')
          if (input instanceof HTMLInputElement) input.focus()
          return
        }
        if (password !== data.get('confirmation')) {
          setValidation({ confirmation: 'Mật khẩu xác nhận không khớp.' })
          ;(element.elements.namedItem('confirmation') as HTMLInputElement).focus()
          return
        }
        for (const name of ['password', 'confirmation']) (element.elements.namedItem(name) as HTMLInputElement).value = ''
        setVisible(undefined)
        void mutation.run(() => adminApi.createUser(username, password), (account) => { setCreated(account); onCreated() })
      }}>
      <fieldset disabled={mutation.pending || !!maintenance} className="min-w-0 space-y-5">
        {(['username', 'password', 'confirmation'] as const).map((name) => {
          const label = { username: 'Tên đăng nhập', password: 'Mật khẩu', confirmation: 'Nhập lại mật khẩu' }[name]
          const error = validation[name] ?? (mutation.error instanceof ApiError
            ? mutation.error.fieldErrors.find((field) => field.field === name)?.message : undefined)
          const secret = name !== 'username'
          return <Field key={name} label={label} error={error}>{(props) => <div className="relative">
            <input {...props} name={name} data-initial-focus={name === 'username' || undefined} required maxLength={secret ? 1024 : 128}
              minLength={secret ? 10 : undefined} pattern={secret ? undefined : '[A-Za-z0-9][A-Za-z0-9._-]*'}
              autoComplete={secret ? 'new-password' : 'off'} autoCapitalize="none" spellCheck={false}
              type={secret && visible !== name ? 'password' : 'text'} className={`read-select !h-12 ${secret ? 'account-password pr-12' : ''}`} />
            {secret && <button type="button" aria-label={(visible === name ? 'Ẩn ' : 'Hiện ') + label.toLowerCase()}
              aria-pressed={visible === name} className="absolute right-0 top-0 flex h-12 w-12 items-center justify-center rounded-control text-text-secondary hover:text-text-primary"
              onBlur={() => setVisible(undefined)} onClick={() => setVisible(visible === name ? undefined : name)}>
              {visible === name ? <EyeOff size={20} aria-hidden="true" /> : <Eye size={20} aria-hidden="true" />}
            </button>}
          </div>}</Field>
        })}
      </fieldset>
      {mutation.error != null && <ErrorBanner error={mutation.error} />}
      {maintenance && <ErrorBanner error={maintenance} />}
      <div className="flex flex-wrap justify-end gap-3 pt-2">
        <Button variant="secondary" disabled={mutation.pending} onClick={close}>Hủy</Button>
        <Button type="submit" disabled={!!maintenance} loading={mutation.pending} loadingLabel="Đang tạo…">Tạo tài khoản</Button>
      </div>
    </ValidatedForm>}
  </Modal>
}
