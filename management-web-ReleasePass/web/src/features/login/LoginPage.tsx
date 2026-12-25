import { zodResolver } from '@hookform/resolvers/zod'
import { ShieldCheck } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useForm } from 'react-hook-form'
import { Navigate, useLocation } from 'react-router-dom'
import { z } from 'zod'
import { ApiError } from '@/api/client'
import { useSession } from '@/auth/session-context'
import { Button } from '@/components/ui/Button'
import { PageState } from '@/components/ui/PageState'
import { ErrorBanner } from '@/components/ErrorBanner'
import { MaintenanceBanner } from '@/components/MaintenanceBanner'

const loginSchema = z.object({
  username: z.string().trim().min(1, 'Nhập tên đăng nhập.').max(128, 'Tối đa 128 ký tự.'),
  password: z.string().min(1, 'Nhập mật khẩu.').max(1024, 'Tối đa 1024 ký tự.'),
})
type Credentials = z.infer<typeof loginSchema>

export function LoginPage() {
  const { signedIn, sessionError, maintenance, login, restoring } = useSession()
  const returnToChange: unknown = useLocation().state?.profileChange
  const { register, setError, resetField, handleSubmit, formState: { errors, isSubmitting } } =
    useForm<Credentials>({ resolver: zodResolver(loginSchema) })
  const [failure, setFailure] = useState<unknown>(null)
  const [retryUntil, setRetryUntil] = useState(0)
  const [now, setNow] = useState(Date.now)
  const remaining = Math.max(0, Math.ceil((retryUntil - now) / 1000))

  useEffect(() => {
    if (remaining === 0) return
    const timer = window.setTimeout(() => setNow(Date.now()), 250)
    return () => window.clearTimeout(timer)
  }, [now, remaining])

  async function submit({ username, password }: Credentials) {
    if (remaining > 0 || maintenance) return
    setFailure(null)
    try {
      await login(username, password)
    } catch (error) {
      resetField('password')
      setFailure(error)
      if (error instanceof ApiError && error.code === 'LOGIN_RATE_LIMITED') {
        const current = Date.now()
        setNow(current)
        setRetryUntil(current + (error.retryAfter ?? 60) * 1000)
      }
      if (error instanceof ApiError && error.status === 422) {
        for (const field of error.fieldErrors) {
          if (field.field === 'username' || field.field === 'password') setError(field.field, { message: field.message })
        }
      }
    }
  }

  if (restoring) return <main className="p-6"><PageState state="loading" message="Đang khôi phục phiên…" /></main>
  if (signedIn) return <Navigate to={typeof returnToChange === 'string'
    ? '/my-profile?' + new URLSearchParams({ change: returnToChange }) : '/dashboard'} replace />
  const error = failure instanceof ApiError && failure.code === 'BACKUP_IN_PROGRESS' ? sessionError : failure ?? sessionError
  return (
    <main className="grid min-h-dvh lg:grid-cols-[1fr_1fr]">
      <section className="flex flex-col justify-between gap-10 bg-sidebar px-8 py-10 text-white sm:px-14 lg:px-20 lg:py-14">
        <div className="flex items-center gap-3">
          <span className="grid size-11 shrink-0 place-items-center rounded-xl bg-accent text-accent-foreground">
            <ShieldCheck aria-hidden="true" size={24} />
          </span>
          <span className="flex flex-col gap-0.5">
            <span className="text-lg font-extrabold tracking-[0.14em] text-white">RELEASEPASS</span>
            <span className="text-[10px] font-semibold tracking-[0.2em] text-sidebar-muted">APK RELEASE CONTROL</span>
          </span>
        </div>
        <div className="max-w-lg space-y-8">
          <div aria-hidden="true" className="relative hidden h-56 sm:block">
            <div className="absolute top-0 left-16 h-48 w-80 -rotate-6 rounded-2xl border border-text-secondary bg-nav-background" />
            <div className="absolute top-5 left-0 flex h-50 w-84 flex-col justify-between rounded-2xl border border-text-secondary bg-nav-background p-6">
              <div className="flex items-center justify-between">
                <span className="h-9 w-12 rounded-lg bg-accent" />
                <span className="text-[11px] font-bold tracking-[0.16em] text-sidebar-muted">ECDSA P-256</span>
              </div>
              <span className="font-mono text-lg tracking-[0.18em] text-surface-subtle">•••• •••• ••••</span>
            </div>
          </div>
          <div>
            <p className="text-4xl font-extrabold leading-tight tracking-tight text-white sm:text-5xl">Ký bằng thẻ.<br />Cài đúng một lần.</p>
          </div>
        </div>
        <p className="text-xs text-sidebar-muted">© {new Date().getFullYear()} ReleasePass</p>
      </section>
      <section className="grid place-items-center px-6 py-12 sm:px-10">
        <div className="w-full max-w-sm">
          <h1 className="text-page font-bold">Đăng nhập</h1>
          <div className="mt-5 space-y-3">
            <MaintenanceBanner />
            {sessionError && <PageState state="expired" />}
            {error && error !== maintenance ? <ErrorBanner error={error} /> : null}
          </div>
          <form onSubmit={(event) => void handleSubmit(submit)(event)} className="mt-5 space-y-5" noValidate>
            <div>
              <label className="block text-sm font-semibold" htmlFor="username">Tên đăng nhập</label>
              <input id="username" autoComplete="username" aria-invalid={!!errors.username}
                aria-describedby={errors.username ? 'username-error' : undefined}
                className="mt-2 min-h-12 w-full rounded-xl border border-input bg-white px-3.5" {...register('username')} />
              {errors.username && <p id="username-error" className="mt-1 text-sm text-destructive">{errors.username.message}</p>}
            </div>
            <div>
              <label className="block text-sm font-semibold" htmlFor="password">Mật khẩu</label>
              <input id="password" type="password" autoComplete="current-password" aria-invalid={!!errors.password}
                aria-describedby={errors.password ? 'password-error' : undefined}
                className="mt-2 min-h-12 w-full rounded-xl border border-input bg-white px-3.5" {...register('password')} />
              {errors.password && <p id="password-error" className="mt-1 text-sm text-destructive">{errors.password.message}</p>}
            </div>
            {remaining > 0 && <p role="timer" className="text-sm text-muted-foreground">Thử lại sau {remaining} giây.</p>}
            <Button type="submit" disabled={remaining > 0 || !!maintenance} loading={isSubmitting}
              loadingLabel="Đang đăng nhập…" className="w-full">Đăng nhập</Button>
          </form>
        </div>
      </section>
    </main>
  )
}
