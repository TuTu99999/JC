import { zodResolver } from '@hookform/resolvers/zod'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { z } from 'zod'
import { apiJson } from '@/api/client'
import { cardsApi, type ProfilePhoto } from '@/api/endpoints/cards'
import { cardLabApi } from '@/api/endpoints/extended/card-lab'
import { useSession } from '@/auth/session-context'
import { BridgeFrame } from '@/bridge/BridgeFrame'
import { CardConnectionProvider } from '@/bridge/CardConnectionProvider'
import { ErrorBanner } from '@/components/ErrorBanner'
import { NotificationBell } from '@/components/NotificationBell'
import { Button } from '@/components/ui/Button'
import { Field } from '@/components/ui/Field'
import { PinRecovery } from '@/features/cards/PinRecovery'
import { PinAssistanceOptions } from '@/features/cards/PinAssistanceOptions'
import type { PinPurpose } from '@/features/cards/pin-assistance'
import { PhotoInput, ProfileInputs } from '@/features/cards/ProfileInputs'
import { fieldDefaults, profileFields } from '@/features/cards/profile-fields'
import type { Me } from '@/types/phase-one'
import { employeeCode } from '@/lib/validation'
import { ApiError } from '@/api/client'

export function ActivateCardPage({ user }: { user: Me }) {
  const { logout } = useSession()
  const cache = useQueryClient()
  const [recovering, setRecovering] = useState<PinPurpose>()
  const [attempt, setAttempt] = useState(0)
  const me = useQuery({ queryKey: ['me'], queryFn: ({ signal }) => apiJson<Me>('/me', { signal }),
    refetchInterval: user.activation_card_id ? false : 10_000, refetchIntervalInBackground: false })
  const current = me.data ?? user
  const cardId = current.activation_card_id
  // Admin-issued cards start at PIN 111111; new accounts issue their own card here.
  const cardholder = current.memberships.some(({ role }) => role === 'DEVELOPER' || role === 'APPROVER')
  const title = cardId ? 'Thiết lập PIN của bạn' : cardholder ? 'Tạo thẻ của bạn' : 'Chờ phân quyền'
  return <CardConnectionProvider enabled>
    <main className="flex min-h-screen items-center justify-center bg-background p-5">
      <section className="panel w-full max-w-lg space-y-5">
        <div className="flex items-center justify-between"><strong>ReleasePass</strong><NotificationBell /></div>
        {!recovering && <div><h1 className="text-page font-bold">{title}</h1>
          <p className="mt-2 text-sm text-text-secondary">{cardId ? 'PIN ban đầu: 111111. Tạo PIN riêng gồm 6 chữ số để tiếp tục.'
            : cardholder ? 'Điền thông tin cá nhân, rồi đặt PIN 6 chữ số. Hệ thống tạo thẻ và mã hóa dữ liệu trên thẻ.'
              : 'Admin cần gán bạn vào dự án với vai trò Developer hoặc Approver.'}</p></div>}
        {me.error && <ErrorBanner error={me.error} />}
        {cardId && !recovering && <BridgeFrame key={attempt} flow="change-pin" operationId={cardId} compact
          onStatus={() => undefined} reconcile={() => { void cache.invalidateQueries({ queryKey: ['me'] }) }} />}
        {cardId && !recovering && <PinAssistanceOptions onChoose={setRecovering} />}
        {cardId && recovering && <><Button variant="ghost" onClick={() => setRecovering(undefined)}>Về thiết lập PIN</Button><PinRecovery key={recovering} cardId={cardId} purpose={recovering} /></>}
        {!cardId && cardholder && <SelfEnrollment key={attempt} user={user} />}
        <div className="flex gap-2"><Button variant="secondary" onClick={() => {
          setAttempt((value) => value + 1); void cache.invalidateQueries({ queryKey: ['me'] })
        }}>Thử lại</Button><Button variant="ghost" onClick={() => void logout()}>Đăng xuất</Button></div>
      </section>
    </main>
  </CardConnectionProvider>
}

const ownCardFields = profileFields.extend({ employee_code: employeeCode })

function SelfEnrollment({ user }: { user: Me }) {
  const cache = useQueryClient()
  const [enrollment, setEnrollment] = useState<string>()
  const [error, setError] = useState<unknown>()
  const [photo, setPhoto] = useState<ProfilePhoto | null>(null)
  const [photoReady, setPhotoReady] = useState(true)
  const form = useForm<z.input<typeof ownCardFields>, unknown, z.output<typeof ownCardFields>>({
    resolver: zodResolver(ownCardFields), defaultValues: { ...fieldDefaults(undefined, user.username), employee_code: '' } })
  const refresh = () => { void cache.invalidateQueries({ queryKey: ['me'] }) }
  if (enrollment) return <BridgeFrame flow="enroll" operationId={enrollment} allowReconnect={false}
    onStatus={(event) => { if (event.status === 'completed') refresh() }} reconcile={refresh} />
  return <form className="space-y-4" noValidate onSubmit={form.handleSubmit(async (fields) => {
    if (!photoReady) return
    setError(undefined)
    try {
      // The enrollment ticket lives 5 minutes, so it is opened only after the form is filled.
      const operation = await cardsApi.enroll({ user_id: user.id, pin_validity_days: 90, key_validity_days: 365 })
      await cardLabApi.stage(operation.id, { ...fields, photo })
      setEnrollment(operation.id)
    } catch (failure) {
      setError(failure)
      if (failure instanceof ApiError) for (const issue of failure.fieldErrors) {
        const field = (['employee_code', 'display_name', 'email', 'department', 'job_title'] as const)
          .find((name) => issue.field === name || issue.field.endsWith('.' + name))
        if (field) form.setError(field, { message: issue.message }, { shouldFocus: true })
      }
    }
  })}>
    <fieldset disabled={form.formState.isSubmitting} className="space-y-4">
      <Field label="Mã nhân viên" error={form.formState.errors.employee_code?.message}>
        {(props) => <input {...props} {...form.register('employee_code')} className="read-select" maxLength={64} />}
      </Field>
      <ProfileInputs form={form} />
      <PhotoInput photo={photo} onChange={setPhoto} onReady={setPhotoReady} serverError={error} />
    </fieldset>
    {error ? <ErrorBanner error={error} /> : null}
    <Button type="submit" loading={form.formState.isSubmitting} disabled={!photoReady}>Tiếp tục đặt PIN</Button>
  </form>
}
