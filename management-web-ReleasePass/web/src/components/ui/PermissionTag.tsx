import { ShieldAlert } from 'lucide-react'
import type { PermissionInfo } from '@/lib/android-permissions'

/** One Android permission: short name, Vietnamese meaning, and a red mark when it is sensitive. */
export function PermissionTag({ item }: { item: PermissionInfo }) {
  return <span title={item.name} className={`inline-flex max-w-full items-center gap-2 rounded-control border px-3 py-1.5 text-sm ${item.sensitive
    ? 'border-danger/30 bg-danger/5 text-danger' : 'border-border bg-surface-subtle text-text-primary'}`}>
    {item.sensitive && <ShieldAlert size={16} aria-hidden="true" className="shrink-0" />}
    <span className="break-all font-mono text-xs font-semibold">{item.short}</span>
    {item.label && <span className={item.sensitive ? '' : 'text-text-secondary'}>· {item.label}</span>}
    {item.sensitive && <span className="sr-only">(quyền nhạy cảm)</span>}
  </span>
}
