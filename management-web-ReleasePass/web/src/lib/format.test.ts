import { expect, it } from 'vitest'
import { compareDecimalStrings, formatBytes, formatEpochSeconds, shortHash } from './format'

it('formats epoch seconds using Vietnam time', () => {
  expect(formatEpochSeconds(1_767_225_600)).toContain('07:00:00')
  expect(formatEpochSeconds(null)).toBe('—')
})

it('compares large values without losing precision', () => {
  expect(compareDecimalStrings('9007199254740993', '9007199254740992')).toBe(1)
  expect(compareDecimalStrings('1', '2')).toBe(-1)
  expect(compareDecimalStrings('001', '1')).toBe(0)
})

it('formats sizes and abbreviates long hashes only', () => {
  expect(formatBytes(0)).toBe('0 B')
  expect(formatBytes(104857600)).toBe('100 MiB')
  expect(shortHash('1234567890abcdef1234567890abcdef')).toBe('12345678…90abcdef')
  expect(shortHash('abc')).toBe('abc')
})

it('groups by the Vietnam calendar day, not UTC', async () => {
  const { formatVietnamDay, vietnamDayKey } = await import('./format')
  // 2025-12-31T17:30:00Z is already 1 January 2026 in Vietnam (UTC+7).
  expect(vietnamDayKey(1_767_202_200)).toBe('2026-01-01')
  expect(vietnamDayKey(1_767_202_200 - 3600)).toBe('2025-12-31')
  expect(formatVietnamDay(1_767_202_200, 1_767_202_200 + 60)).toBe('Hôm nay')
  expect(formatVietnamDay(1_767_202_200, 1_767_202_200 + 86400)).toBe('Hôm qua')
})
