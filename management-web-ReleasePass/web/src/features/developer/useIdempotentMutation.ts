import { useRef, useState } from 'react'
import { ApiError } from '@/api/client'
import type { MutationIntent } from '@/api/idempotency'

type Operation<T> = { intent: MutationIntent; send: (intent: MutationIntent) => Promise<T> }

export function useIdempotentMutation<T>(onSuccess: (result: T) => void, onError?: (error: unknown) => void) {
  const inFlight = useRef(false)
  const retryOperation = useRef<Operation<T> | null>(null)
  const [state, setState] = useState<{ pending: boolean; error: unknown; canRetry: boolean }>({
    pending: false, error: null, canRetry: false,
  })

  async function execute(operation: Operation<T>) {
    if (inFlight.current) return
    inFlight.current = true
    retryOperation.current = null
    setState({ pending: true, error: null, canRetry: false })
    let result: T
    try {
      result = await operation.send(operation.intent)
    } catch (error) {
      const canRetry = error instanceof ApiError && (error.status === 0 || error.status >= 500
        || error.code === 'IDEMPOTENCY_IN_PROGRESS')
      if (canRetry) retryOperation.current = operation
      setState({ pending: false, error, canRetry })
      onError?.(error)
      return
    } finally {
      inFlight.current = false
    }
    setState({ pending: false, error: null, canRetry: false })
    onSuccess(result)
  }

  return {
    ...state,
    run: (intent: MutationIntent, send: Operation<T>['send']) => void execute({ intent, send }),
    retry: () => { if (retryOperation.current) void execute(retryOperation.current) },
  }
}
