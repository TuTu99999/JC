const vietnamTime = new Intl.DateTimeFormat('vi-VN', {
  dateStyle: 'short',
  timeStyle: 'medium',
  timeZone: 'Asia/Ho_Chi_Minh',
})
const vietnamNumber = new Intl.NumberFormat('vi-VN', { maximumFractionDigits: 2 })
const units = ['B', 'KiB', 'MiB', 'GiB', 'TiB']

export function formatEpochSeconds(seconds: number | null): string {
  return seconds === null ? '—' : vietnamTime.format(seconds * 1000)
}

export function compareDecimalStrings(left: string, right: string): -1 | 0 | 1 {
  const a = BigInt(left)
  const b = BigInt(right)
  if (a === b) return 0
  return a < b ? -1 : 1
}

export function formatBytes(bytes: number): string {
  const unit = bytes >= 1024 ? Math.min(Math.floor(Math.log2(bytes) / 10), units.length - 1) : 0
  return `${vietnamNumber.format(bytes / 1024 ** unit)} ${units[unit]}`
}

export function shortHash(hash: string, visible = 8): string {
  return hash.length > visible * 2 ? `${hash.slice(0, visible)}…${hash.slice(-visible)}` : hash
}

const vietnamDay = new Intl.DateTimeFormat('en-CA', { year: 'numeric', month: '2-digit', day: '2-digit', timeZone: 'Asia/Ho_Chi_Minh' })
const vietnamDayLabel = new Intl.DateTimeFormat('vi-VN', { weekday: 'long', day: '2-digit', month: '2-digit', year: 'numeric', timeZone: 'Asia/Ho_Chi_Minh' })
const vietnamClock = new Intl.DateTimeFormat('vi-VN', { timeStyle: 'medium', timeZone: 'Asia/Ho_Chi_Minh' })

/** Calendar day (YYYY-MM-DD) in Vietnam time, for grouping events by day. */
export function vietnamDayKey(seconds: number): string {
  return vietnamDay.format(seconds * 1000)
}

export function formatVietnamDay(seconds: number, now = Date.now() / 1000): string {
  const key = vietnamDayKey(seconds)
  if (key === vietnamDayKey(now)) return 'Hôm nay'
  if (key === vietnamDayKey(now - 86400)) return 'Hôm qua'
  const label = vietnamDayLabel.format(seconds * 1000)
  return label.charAt(0).toUpperCase() + label.slice(1)
}

export function formatClock(seconds: number): string {
  return vietnamClock.format(seconds * 1000)
}
