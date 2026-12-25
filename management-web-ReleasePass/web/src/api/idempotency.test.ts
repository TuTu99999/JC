import { expect, it } from 'vitest'
import { createJsonMutationIntent, mutationOptions } from './idempotency'

it('retries with the same serialized body and key even if the form changes', () => {
  const draft = { reason: 'original' }
  const intent = createJsonMutationIntent(draft)
  const first = mutationOptions(intent)
  draft.reason = 'edited'
  const retry = mutationOptions(intent)
  expect(retry.body).toBe('{"reason":"original"}')
  expect(retry.headers).toEqual(first.headers)
  expect(new Headers(retry.headers).get('Idempotency-Key')).toBe(intent.key)
  expect(createJsonMutationIntent(draft).key).not.toBe(intent.key)
})
