import { ErrorBanner } from '@/components/ErrorBanner'

export function MutationFeedback({ error, canRetry, retry, disabled }: {
  error: unknown; canRetry: boolean; retry: () => void; disabled?: boolean
}) {
  if (!error) return null
  return <div className="space-y-2">
    <ErrorBanner error={error} />
    {canRetry && <button type="button" disabled={disabled} className="read-button" onClick={retry}>Thử lại</button>}
  </div>
}
