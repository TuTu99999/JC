import { zodResolver } from '@hookform/resolvers/zod'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { useForm } from 'react-hook-form'
import type { z } from 'zod'
import { ApiError } from '@/api/client'
import { cardsApi, type CardRecord, type Profile, type ProfileChange, type ProfileChangeInput, type ProfilePhoto } from '@/api/endpoints/cards'
import { cardLabApi } from '@/api/endpoints/extended/card-lab'
import { createJsonMutationIntent } from '@/api/idempotency'
import { useSession } from '@/auth/session-context'
import { ErrorBanner } from '@/components/ErrorBanner'
import { QueryView } from '@/components/ReadUI'
import { Button } from '@/components/ui/Button'
import { Field } from '@/components/ui/Field'
import { isMockMode } from '@/config/features'
import { useIdempotentMutation } from '@/features/developer/useIdempotentMutation'
import { ProfileChangeTracker } from './ProfileChangeTracker'
import { PhotoInput, ProfileInputs } from './ProfileInputs'
import { fieldDefaults, profileFields, profileKeys, profileLabels } from './profile-fields'

export function CardProfile({ card, changeId, onChangeId }: {
  card: CardRecord; changeId?: string; onChangeId: (id?: string) => void
}) {
  const profile = useQuery({
    queryKey: ['admin-card-profile', card.id], queryFn: async ({ signal }) => isMockMode
      ? cardLabApi.profile(card.id, signal) : { profile: await cardsApi.profile(card.id, signal) }, gcTime: 0,
  })
  if (changeId) return <TrackedChange id={changeId} onDone={() => {
    onChangeId()
    void profile.refetch()
  }} />
  return <QueryView query={profile}>{({ profile }) => <section className="space-y-5">
    <CurrentPhoto card={card.id} enabled={!!profile?.photo_sha256} />
    <dl className="grid gap-5 sm:grid-cols-2">
      <div><dt className="text-sm text-text-secondary">Mã nhân viên</dt><dd>{profile?.employee_code || 'Chưa cập nhật'}</dd></div>
      {profileKeys.map((key) => <div key={key}><dt className="text-sm text-text-secondary">{profileLabels[key]}</dt>
        <dd className="break-words">{profile?.[key] || 'Chưa cập nhật'}</dd></div>)}
    </dl>
  </section>}</QueryView>
}

export function OwnerProfileEditor({ cardId, status, profile, onCreated, onCancel }: {
  cardId: string; status: CardRecord['status']; profile: Profile
  onCreated: (change: ProfileChange) => void; onCancel: () => void
}) {
  return <section className="panel space-y-5" aria-label="Sửa hồ sơ của tôi">
    <h2 className="section-title">Sửa hồ sơ</h2>
    <ProfileEditor card={{ id: cardId, status, owner_display_name: profile.display_name }}
      profile={profile} onCreated={onCreated} onCancel={onCancel} />
  </section>
}

function TrackedChange({ id, onDone }: { id: string; onDone: () => void }) {
  const change = useQuery({
    queryKey: ['admin-card-change', id], queryFn: ({ signal }) => cardsApi.change(id, signal), gcTime: 0,
  })
  return <QueryView query={change}>{(initial) => <ProfileChangeTracker initial={initial} onDone={onDone} />}</QueryView>
}

function CurrentPhoto({ card, enabled }: { card: string; enabled: boolean }) {
  const photo = useQuery({
    queryKey: ['admin-card-photo', card], gcTime: 0, enabled,
    queryFn: async ({ signal }) => {
      try { return await cardsApi.photo(card, signal) }
      catch (error) {
        if (error instanceof ApiError && error.status === 404) return null
        throw error
      }
    },
  })
  const [url, setUrl] = useState('')
  useEffect(() => {
    if (!photo.data) return
    const objectUrl = URL.createObjectURL(photo.data)
    setUrl(objectUrl)
    return () => URL.revokeObjectURL(objectUrl)
  }, [photo.data])
  if (!enabled) return <p>Chưa có ảnh hồ sơ.</p>
  return <QueryView query={photo}>{(blob) => blob
    ? url && <img src={url} alt="Ảnh hồ sơ hiện tại" className="size-28 rounded-control object-contain" />
    : <p>Chưa có ảnh hồ sơ.</p>}</QueryView>
}

function ProfileEditor({ card, profile, onCreated, onCancel }: {
  card: Pick<CardRecord, 'id' | 'status' | 'owner_display_name'>; profile?: Profile; onCreated: (change: ProfileChange) => void
  onCancel: () => void
}) {
  const client = useQueryClient()
  const { maintenance } = useSession()
  const before = fieldDefaults(profile, card.owner_display_name)
  const form = useForm<z.input<typeof profileFields>, unknown, z.output<typeof profileFields>>({
    resolver: zodResolver(profileFields), defaultValues: before,
  })
  const [photo, setPhoto] = useState<ProfilePhoto | null>(null)
  const [photoReady, setPhotoReady] = useState(true)
  const mutation = useIdempotentMutation<ProfileChange>((change) => {
    void client.invalidateQueries({ queryKey: ['admin-audit'] })
    onCreated(change)
  }, (error) => {
    if (!(error instanceof ApiError)) return
    for (const key of profileKeys) {
      const field = error.fieldErrors.find(({ field }) => field === key || field.endsWith('.' + key))
      if (field) form.setError(key, { message: field.message })
    }
  })
  const readOnly = card.status !== 'ACTIVE' || !!maintenance
  return <section className="space-y-3">
    <CurrentPhoto card={card.id} enabled={profile ? !!profile.photo_sha256 : true} />
    <Field label="Mã nhân viên">{(props) => <input {...props} className="read-select" readOnly
      value={profile?.employee_code ?? ''} placeholder="Chưa có dữ liệu từ backend" />}</Field>
    {!profile && <p>Backend hiện cung cấp ảnh hồ sơ. Các trường định danh cần API đọc hồ sơ theo thẻ để xem và sửa tại đây.</p>}
    <form className="space-y-4" noValidate onSubmit={form.handleSubmit((fields) => {
      if (readOnly || mutation.pending || mutation.canRetry || !photoReady) return
      const fieldsChanged = profile && profileKeys.some((key) => (fields[key] ?? '') !== before[key])
      if (!fieldsChanged && !photo) return
      const change: ProfileChangeInput = { fields: fieldsChanged ? fields : null, photo }
      mutation.run(createJsonMutationIntent(change), (intent) => cardsApi.createChange(card.id, intent))
    })}>
      <fieldset className="space-y-3" disabled={readOnly || mutation.pending || mutation.canRetry}>
        {profile && <ProfileInputs form={form} />}
        <PhotoInput photo={photo} onChange={setPhoto} onReady={setPhotoReady} serverError={mutation.error} />
      </fieldset>
      {mutation.error ? <ErrorBanner error={mutation.error} /> : null}
      <div className="flex flex-wrap justify-end gap-3">
      <Button type="button" variant="secondary" disabled={mutation.pending || mutation.canRetry} onClick={onCancel}>Hủy</Button>
      {mutation.canRetry
        ? <Button type="button" disabled={readOnly} onClick={mutation.retry}>Thử lại</Button>
        : <Button type="submit" loading={mutation.pending}
          disabled={readOnly || !photoReady || (!photo && !form.formState.isDirty)}>Tiếp tục</Button>}
      </div>
    </form>
  </section>
}
