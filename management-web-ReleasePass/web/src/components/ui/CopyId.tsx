import { Check, ChevronDown, Copy } from 'lucide-react'
import { useId, useState } from 'react'
import { shortHash } from '@/lib/format'

type Props = { value: string; label: string; disabled?: boolean }

export function CopyControl({ value, label, disabled }: Props) {
  const [feedback, setFeedback] = useState<{ value: string; text: string }>()
  const [loading, setLoading] = useState(false)
  async function copy() {
    setLoading(true)
    try {
      await navigator.clipboard.writeText(value)
      setFeedback({ value, text: 'Đã sao chép' })
    } catch {
      setFeedback({ value, text: 'Không thể sao chép' })
    } finally {
      setLoading(false)
    }
  }
  const result = feedback?.value === value ? feedback.text : ''
  const Icon = result === 'Đã sao chép' ? Check : Copy
  return <span className="inline-flex max-w-full flex-wrap items-center gap-1 align-middle">
    <button type="button" aria-label={`Sao chép ${label}`} title={`Sao chép ${label}`} disabled={disabled || loading}
      aria-busy={loading || undefined}
      className="inline-grid size-11 shrink-0 place-items-center rounded-control text-text-secondary enabled:hover:bg-surface-subtle"
      onClick={() => void copy()}><Icon aria-hidden="true" size={20} /></button>
    <span role="status" className={result === 'Không thể sao chép' ? 'text-xs text-danger' : 'sr-only'}>
      {loading ? 'Đang sao chép…' : result}
    </span>
  </span>
}

export function CopyId({ value, label, disabled }: Props) {
  const [expanded, setExpanded] = useState(false)
  const fullId = useId()
  if (!value) return <span>{label} chưa có</span>
  return <div className="flex flex-wrap items-start gap-1">
    <div className="min-w-0">
      <button type="button" className="inline-flex min-h-11 items-center gap-1 rounded-control"
        aria-controls={fullId} aria-expanded={expanded} onClick={() => setExpanded(!expanded)}>
        <ChevronDown size={16} aria-hidden="true" />
        <span className="sr-only">Mã đầy đủ {label} </span>
        <code title={value} className="break-all text-xs">{shortHash(value)}</code>
      </button>
      <div id={fullId} hidden={!expanded}><code className="block break-all text-xs">{value}</code></div>
    </div>
    <CopyControl value={value} label={label} disabled={disabled} />
  </div>
}
