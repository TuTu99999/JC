import { z } from 'zod'

// These ranges deliberately reject invisible controls in user-entered text.
// eslint-disable-next-line no-control-regex
export const hiddenCharacters = /[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff]/u
export const utf8Bytes = (value: string) => new TextEncoder().encode(value.normalize('NFC')).length
export function validEmail(value: string) {
  if (!value) return true
  if (value.length > 254 || value.split('@').length !== 2) return false
  const [local, host] = value.split('@')
  if (new TextEncoder().encode(local).length > 64 || !/^[A-Za-z0-9!#$%&'*+/=?^_`{|}~.-]+$/.test(local)
    || local.startsWith('.') || local.endsWith('.') || local.includes('..') || /[\s/:?#%\\]/u.test(host)) return false
  try {
    const domain = new URL(`http://${host}`).hostname
    return domain.includes('.') && domain.split('.').every((part) => /^[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?$/.test(part))
  } catch { return false }
}
export const plainText = (maximum: number) => z.string().trim().max(maximum, `Tối đa ${maximum} ký tự.`)
  .refine((value) => !hiddenCharacters.test(value), 'Không dùng ký tự điều khiển hoặc ký tự ẩn.')
export const cardText = (maximum: number) => plainText(maximum)
  .refine((value) => utf8Bytes(value) <= maximum, `Tối đa ${maximum} byte UTF-8 khi lưu lên thẻ; hãy rút gọn.`)
export const employeeCode = cardText(64).refine((value) => !!value, 'Nhập mã nhân viên.').refine((value) => !value || /^[A-Za-z0-9][A-Za-z0-9._/-]*$/.test(value),
  'Mã nhân viên chỉ gồm chữ không dấu, số và các dấu . _ / -; bắt đầu bằng chữ hoặc số.')
