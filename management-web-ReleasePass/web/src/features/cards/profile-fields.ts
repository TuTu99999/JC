import type { Profile, ProfilePhoto } from '@/api/endpoints/cards'
import { cardText, validEmail } from '@/lib/validation'
import { z } from 'zod'

const optionalText = cardText(128).transform((value) => value || null)
export const profileFields = z.object({
  display_name: cardText(128).refine((value) => !!value, 'Nhập họ tên.'),
  department: optionalText,
  job_title: optionalText,
  email: cardText(128).refine(validEmail,
    'Email không hợp lệ.').transform((value) => value || null),
})

export const profileLabels = {
  display_name: 'Họ tên', department: 'Đơn vị', job_title: 'Chức vụ', email: 'Email',
} as const
export const profileKeys = Object.keys(profileLabels) as (keyof typeof profileLabels)[]
export const fieldDefaults = (profile?: Profile, name = ''): z.input<typeof profileFields> => ({
  display_name: profile?.display_name ?? name, department: profile?.department ?? '',
  job_title: profile?.job_title ?? '', email: profile?.email ?? '',
})
export const photoSource = (photo: ProfilePhoto) => `data:${photo.content_type};base64,${photo.data_base64}`
