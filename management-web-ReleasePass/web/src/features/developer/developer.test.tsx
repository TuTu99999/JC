import { act, renderHook, waitFor } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import { ApiError } from '@/api/client'
import { createJsonMutationIntent } from '@/api/idempotency'
import { useIdempotentMutation } from './useIdempotentMutation'
import { apkFileError, maxApkBytes } from './validation'

it('accepts APKs up to 100 MiB and rejects empty, oversized, or other files', () => {
  expect(apkFileError({ name: 'demo.APK', size: maxApkBytes })).toBe('')
  expect(apkFileError({ name: 'demo.apk', size: maxApkBytes + 1 })).toMatch(/100 MiB/)
  expect(apkFileError({ name: 'demo.apk', size: 0 })).not.toBe('')
  expect(apkFileError({ name: 'demo.zip', size: 2 })).not.toBe('')
})

it('retries only on demand with the original key and serialized body', async () => {
  const saved = vi.fn()
  const send = vi.fn().mockRejectedValueOnce(new ApiError(0, 'BACKEND_UNAVAILABLE', 'Offline'))
    .mockResolvedValueOnce('saved')
  const { result } = renderHook(() => useIdempotentMutation(saved))
  const intent = createJsonMutationIntent({ reason: 'original' })
  act(() => result.current.run(intent, send))
  await waitFor(() => expect(result.current.canRetry).toBe(true))
  expect(send).toHaveBeenCalledTimes(1)
  act(() => result.current.retry())
  await waitFor(() => expect(saved).toHaveBeenCalledWith('saved'))
  expect(send.mock.calls).toEqual([[intent], [intent]])
  expect(send.mock.calls[1][0].body).toBe('{"reason":"original"}')
})

it('requires a new intent after a field validation error', async () => {
  const error = new ApiError(422, 'VALIDATION_ERROR', 'Invalid', [{ field: 'reason', message: 'Required' }])
  const onError = vi.fn()
  const send = vi.fn().mockRejectedValue(error)
  const { result } = renderHook(() => useIdempotentMutation(vi.fn(), onError))
  act(() => result.current.run(createJsonMutationIntent({}), send))
  await waitFor(() => expect(onError).toHaveBeenCalledWith(error))
  expect(result.current.canRetry).toBe(false)
})
