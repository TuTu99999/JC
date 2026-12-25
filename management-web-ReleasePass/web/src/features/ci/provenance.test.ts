import { expect, test } from 'vitest'
import { mockArtifacts } from '@/mocks/seed'
import { compareUrl } from './provenance'

const ci = (commit_sha: string, repository = 'TuTu99999/Smart-Card') => ({
  run_id: 1, run_number: 1, run_url: 'https://github.com/x', repository, commit_sha,
  branch: 'main', actor: 'TuTu99999', commit_message: null, built_at: 0,
})
const apk = mockArtifacts[0].artifact

test('links the GitHub diff only between two CI builds of the same repository', () => {
  const base = { ...apk, ci: ci('a'.repeat(40)) }
  const next = { ...apk, ci: ci('b'.repeat(40)) }
  expect(compareUrl(base, next)).toBe(`https://github.com/TuTu99999/Smart-Card/compare/${'a'.repeat(40)}...${'b'.repeat(40)}`)
  expect(compareUrl(null, next)).toBeNull()
  expect(compareUrl({ ...apk, ci: null }, next)).toBeNull()
  expect(compareUrl(base, { ...apk, ci: ci('b'.repeat(40), 'other/repo') })).toBeNull()
  expect(compareUrl(base, base)).toBeNull()
  const rollback = { ...apk, ci: { ...ci('c'.repeat(40)), built_at: -1 } }
  expect(compareUrl(base, rollback)).toBe(`https://github.com/TuTu99999/Smart-Card/compare/${'c'.repeat(40)}...${'a'.repeat(40)}`)
})
