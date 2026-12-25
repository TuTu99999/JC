import { formatEpochSeconds } from '@/lib/format'
import { EmptyState } from './EmptyState'

export function Timeline({ entries }: {
  entries: { id: string; actor: string; action: string; result: string; seconds: number }[]
}) {
  if (!entries.length) return <EmptyState>Chưa có sự kiện lịch sử.</EmptyState>
  return <ol className="space-y-4 border-s border-border ps-4">
    {entries.map(({ id, actor, action, result, seconds }) => <li key={id}>
      <p><strong>{actor}</strong> · {action}</p><p>{result}</p>
      <time className="text-xs text-text-secondary" dateTime={new Date(seconds * 1000).toISOString()}>
        {formatEpochSeconds(seconds)} (giờ Việt Nam)
      </time>
    </li>)}
  </ol>
}
