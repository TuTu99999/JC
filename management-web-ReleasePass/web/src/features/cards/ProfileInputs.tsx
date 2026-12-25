import { useRef, useState, type ChangeEvent } from 'react'
import type { FieldErrors, UseFormRegisterReturn } from 'react-hook-form'
import { Field } from '@/components/ui/Field'
import { Button } from '@/components/ui/Button'
import type { ProfilePhoto } from '@/api/endpoints/cards'
import { photoSource, profileKeys, profileLabels } from './profile-fields'
import { ApiError } from '@/api/client'

export function ProfileInputs({ form }: {
  form: {
    register: (name: keyof typeof profileLabels) => UseFormRegisterReturn
    formState: { errors: FieldErrors<Record<keyof typeof profileLabels, string>> }
  }
}) {
  return <div className="grid gap-3 sm:grid-cols-2">
    {profileKeys.map((name) => <Field key={name} label={profileLabels[name]} error={form.formState.errors[name]?.message}>
      {(props) => <input {...props} {...form.register(name)} className="read-select"
        type={name === 'email' ? 'email' : 'text'} maxLength={name === 'email' ? 254 : 128} />}
    </Field>)}
  </div>
}

const maxPhotoBytes = 32000

async function optimize(file: File): Promise<ProfilePhoto> {
  if (file.size === 0) throw new Error('Ảnh đang trống. Chọn tệp ảnh khác.')
  if (!['image/jpeg', 'image/png'].includes(file.type)) throw new Error('Chỉ nhận ảnh JPEG hoặc PNG.')
  if (file.size > 10 * 1024 * 1024) throw new Error('Ảnh gốc tối đa 10 MiB. Chọn ảnh nhỏ hơn.')
  const bitmap = await createImageBitmap(file)
  try {
    const canvas = document.createElement('canvas')
    const context = canvas.getContext('2d')
    if (!context) throw new Error()
    for (const edge of [256, 192, 128, 96]) {
      const scale = Math.min(1, edge / Math.max(bitmap.width, bitmap.height))
      canvas.width = Math.max(1, Math.round(bitmap.width * scale))
      canvas.height = Math.max(1, Math.round(bitmap.height * scale))
      context.fillStyle = '#fff'
      context.fillRect(0, 0, canvas.width, canvas.height)
      context.drawImage(bitmap, 0, 0, canvas.width, canvas.height)
      const data = canvas.toDataURL('image/jpeg', 0.8).split(',')[1]
      if (data && atob(data).length <= maxPhotoBytes) return { content_type: 'image/jpeg', data_base64: data }
    }
    throw new Error()
  } finally {
    bitmap.close()
  }
}

export function PhotoInput({ photo, onChange, onReady, serverError }: {
  photo: ProfilePhoto | null; onChange: (photo: ProfilePhoto | null) => void; onReady: (ready: boolean) => void
  serverError?: unknown
}) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const input = useRef<HTMLInputElement>(null)
  async function select(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0]
    setError('')
    onChange(null)
    onReady(!file)
    if (!file) return
    setBusy(true)
    try {
      onChange(await optimize(file))
      onReady(true)
    } catch (failure) {
      setError(failure instanceof Error && ['Ảnh đang trống.', 'Chỉ nhận ảnh', 'Ảnh gốc'].some((text) => failure.message.startsWith(text))
        ? failure.message : 'Không đọc được ảnh. Chọn ảnh JPEG hoặc PNG nguyên vẹn khác.')
    } finally {
      setBusy(false)
    }
  }
  return <div className="space-y-2">
    <Field label="Ảnh hồ sơ" error={error || (serverError && serverError instanceof ApiError
      ? serverError.fieldErrors.find(({ field }) => field === 'photo' || field.startsWith('photo.'))?.message : undefined)}>
      {(props) => <input {...props} ref={input} type="file" accept="image/jpeg,image/png" disabled={busy}
        className="block max-w-full" onChange={(event) => void select(event)} />}
    </Field>
    {busy && <p role="status">Đang tối ưu ảnh…</p>}
    {photo && <img src={photoSource(photo)} alt="Xem trước ảnh đã tối ưu" className="size-28 rounded-control object-contain" />}
    {(photo || error) && !busy && <Button variant="secondary" onClick={() => {
      if (input.current) input.current.value = ''
      setError('')
      onChange(null)
      onReady(true)
    }}>Bỏ ảnh đã chọn</Button>}
  </div>
}
