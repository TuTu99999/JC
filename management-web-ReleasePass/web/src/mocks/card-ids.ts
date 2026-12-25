import { z } from 'zod'

export const cardIdInput = z.union([z.uuid(), z.string().regex(/^RP-[0-9]{4}[A-Z]-(?!0000)[0-9]{4}$/)])

const counters = new Map<number, number>()
export function nextMockCardId(): string {
  const year = Number(new Intl.DateTimeFormat('en', { year: 'numeric', timeZone: 'Asia/Ho_Chi_Minh' }).format(new Date()))
  const number = (counters.get(year) ?? 0) + 1
  if (number > 26 * 9999) throw new Error('Card serial capacity exhausted')
  counters.set(year, number)
  return `RP-${year}${String.fromCharCode(65 + Math.floor((number - 1) / 9999))}-${String((number - 1) % 9999 + 1).padStart(4, '0')}`
}
