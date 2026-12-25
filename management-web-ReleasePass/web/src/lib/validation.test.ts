import { expect, it } from 'vitest'
import { profileFields } from '@/features/cards/profile-fields'
import { employeeCode, utf8Bytes } from './validation'

it('validates profile text by actual card bytes, email and employee format', () => {
  const valid = { display_name: 'Phạm Khắc Tú', email: 'tu@example.test', department: 'QA', job_title: 'Người duyệt' }
  expect(profileFields.safeParse(valid).success).toBe(true)
  for (const [field, value] of [['email', 'wrong'], ['email', 'a..b@example.test'], ['display_name', '   '],
    ['display_name', 'ấ'.repeat(43)], ['job_title', 'a\u200bb']]) {
    const result = profileFields.safeParse({ ...valid, [field]: value })
    expect(result.success).toBe(false)
    if (!result.success) expect(result.error.issues.some((issue) => issue.path[0] === field)).toBe(true)
  }
  expect(employeeCode.safeParse('CT070159').success).toBe(true)
  expect(employeeCode.safeParse(' CT 01 ').success).toBe(false)
  expect(utf8Bytes('ấ')).toBe(3)
  expect(utf8Bytes('Tu\u0301')).toBe(3)
})
