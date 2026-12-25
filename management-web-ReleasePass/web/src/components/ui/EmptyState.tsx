import { FolderOpen } from 'lucide-react'
import type { ReactNode } from 'react'

export function EmptyState({ children, action }: { children: ReactNode; action?: ReactNode }) {
  return <div className="grid place-items-center gap-3 rounded-panel border border-dashed border-border bg-surface p-8 text-center text-text-secondary">
    <FolderOpen aria-hidden="true" size={24} />
    <p>{children}</p>
    {action}
  </div>
}
