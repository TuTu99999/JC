import { formatEpochSeconds } from '@/lib/format'
import { EmptyState } from './EmptyState'
import { InlineFeedback } from './InlineFeedback'

export function EvidencePanel({ entries }: {
  entries: { id: string; label: string; state: 'success' | 'error' | 'warning' | 'info'; result: string; source: string; seconds: number }[]
}) {
  return <section className="panel space-y-3">
    <h2 className="text-section font-semibold">Bằng chứng kiểm chứng</h2>
    {entries.length ? <ul className="space-y-3">{entries.map((entry) => <li key={entry.id}>
      <InlineFeedback state={entry.state}><strong>{entry.label}</strong> · {entry.result}</InlineFeedback>
      <p className="mt-1 text-xs text-text-secondary">{entry.source} · {formatEpochSeconds(entry.seconds)} (giờ Việt Nam)</p>
    </li>)}</ul> : <EmptyState>Chưa có kết quả kiểm chứng.</EmptyState>}
  </section>
}
