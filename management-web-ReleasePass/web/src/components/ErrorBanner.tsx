import { AlertCircle } from 'lucide-react'
import { ApiError } from '@/api/client'
import { getErrorGuidance } from '@/api/errors'
import { ErrorDetails } from './ui/ErrorDetails'

export function ErrorBanner({ error }: { error: unknown }) {
  const code = error instanceof ApiError ? error.code : 'HTTP_ERROR'
  const guidance = getErrorGuidance(code)
  return <div role="alert" className="flex gap-3 rounded-control border border-danger/25 bg-danger-soft p-4 text-danger">
    <AlertCircle aria-hidden="true" size={20} className="shrink-0" />
    <div className="min-w-0">
      <p className="font-semibold">{guidance.message}</p>
      <p className="mt-1">{guidance.action}</p>
      <ErrorDetails code={code} correlationId={error instanceof ApiError ? error.correlationId : null} />
    </div>
  </div>
}
