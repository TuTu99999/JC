import { Children, type ReactNode } from 'react'
import { PAGE_SIZE } from '@/lib/pagination'
import { usePagination } from '@/lib/usePagination'
import { Button } from './Button'

/** With no total, callers fetch one extra item to decide whether another page exists. */
export function Pagination({ label, page, onPageChange, total, hasNext = false, pageSize = PAGE_SIZE, busy = false }: {
  label: string; page: number; onPageChange: (page: number) => void; total?: number
  hasNext?: boolean; pageSize?: number; busy?: boolean
}) {
  if (page === 0 && (total === undefined ? !hasNext : total <= pageSize)) return null
  const pages = total === undefined ? undefined : Math.max(1, Math.ceil(total / pageSize))
  const next = pages === undefined ? hasNext : page + 1 < pages
  return <nav aria-label={label} className="flex flex-wrap items-center justify-between gap-3">
    <p role="status" className="text-sm text-text-secondary">
      Trang {page + 1}{pages !== undefined && ` / ${pages}`}
      {total !== undefined && ` · ${total} mục`}
    </p>
    <div className="flex flex-wrap gap-2">
      <Button variant="secondary" disabled={page === 0 || busy} onClick={() => onPageChange(page - 1)}>Trang trước</Button>
      <Button variant="secondary" disabled={!next || busy} onClick={() => onPageChange(page + 1)}>Trang sau</Button>
    </div>
  </nav>
}

export function PaginatedItems({ label, children, resetKey = '', as: Container = 'div', className, pageSize = PAGE_SIZE }: {
  label: string; children: ReactNode; resetKey?: string; as?: 'div' | 'ul' | 'ol'; className?: string; pageSize?: number
}) {
  const items = Children.toArray(children)
  const { page, setPage, visible } = usePagination(items, resetKey, pageSize)
  if (!items.length) return null
  return <div className="min-w-0 space-y-3">
    <Container className={className}>{visible}</Container>
    <Pagination label={`Phân trang ${label}`} page={page} onPageChange={setPage} total={items.length} pageSize={pageSize} />
  </div>
}
