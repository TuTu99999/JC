import { AlertCircle, CheckCircle2, Info, LoaderCircle } from 'lucide-react'
import type { ReactNode } from 'react'

const tones = {
  info: ['bg-info-soft text-info', Info],
  loading: ['bg-info-soft text-info', LoaderCircle],
  success: ['bg-success-soft text-success', CheckCircle2],
  warning: ['bg-warning-soft text-warning', AlertCircle],
  error: ['bg-danger-soft text-danger', AlertCircle],
} as const

export function InlineFeedback({ state = 'info', children }: { state?: keyof typeof tones; children?: ReactNode }) {
  const [color, Icon] = tones[state]
  return <div aria-live={state === 'error' ? 'assertive' : 'polite'} aria-atomic="true">
    {children && <div className={`flex items-start gap-2 rounded-control p-3 ${color}`}>
      <Icon aria-hidden="true" size={20} className={`shrink-0 ${state === 'loading' ? 'motion-safe:animate-spin' : ''}`} />
      <div className="min-w-0">{children}</div>
    </div>}
  </div>
}
