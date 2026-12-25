import { ArrowDown, ArrowUp, ArrowUpDown } from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { Button } from './Button'
import { EmptyState } from './EmptyState'
import { InlineFeedback } from './InlineFeedback'
import { Skeleton } from './Skeleton'
import { PAGE_SIZE } from '@/lib/pagination'
import { Pagination } from './Pagination'
import { usePagination } from '@/lib/usePagination'

type Column<T> = {
  id: string; label: string; render: (row: T) => ReactNode; compare?: (left: T, right: T) => number
}

export function DataTable<T>({ label, rows, columns, rowKey, pageSize = PAGE_SIZE, pagination = true, resetKey = '', loading, error, emptyMessage = 'Chưa có dữ liệu.' }: {
  label: string; rows: readonly T[]; columns: Column<T>[]; rowKey: (row: T) => string
  pageSize?: number; pagination?: boolean; resetKey?: string; loading?: boolean; error?: string; emptyMessage?: string
}) {
  const [sort, setSort] = useState<{ id: string; descending: boolean }>()
  const size = pagination ? Math.max(1, Math.floor(pageSize) || 1) : Math.max(1, rows.length)
  const compare = columns.find(({ id }) => sort?.id === id)?.compare
  const ordered = compare ? [...rows].sort((a, b) => compare(a, b) * (sort?.descending ? -1 : 1)) : rows
  const { page, setPage, visible } = usePagination(ordered, resetKey, size)

  function order(id: string) {
    setSort({ id, descending: sort?.id === id && !sort.descending })
    setPage(0)
  }

  if (!rows.length) {
    if (loading) return <Skeleton label={`Đang tải ${label}…`} />
    if (error) return <InlineFeedback state="error">{error}</InlineFeedback>
    return <EmptyState>{emptyMessage}</EmptyState>
  }
  return <section aria-label={label} aria-busy={loading || undefined} className="min-w-0 space-y-3">
    <InlineFeedback state={error ? 'error' : 'loading'}>{error || (loading && 'Đang cập nhật…')}</InlineFeedback>
    <div className="hidden overflow-x-auto rounded-panel border border-border bg-surface md:block">
      <table className="read-table w-full text-left" aria-label={label}>
        <thead className="bg-surface-subtle"><tr>{columns.map(({ id, label: heading, compare }) => {
          const active = sort?.id === id
          const Icon = !active ? ArrowUpDown : sort.descending ? ArrowDown : ArrowUp
          return <th key={id} scope="col" aria-sort={active ? sort.descending ? 'descending' : 'ascending' : undefined}>
            {compare ? <Button variant="ghost" onClick={() => order(id)}>
              {heading}<Icon size={16} aria-hidden="true" />
            </Button> : heading}
          </th>
        })}</tr></thead>
        <tbody className="divide-y divide-border">{visible.map((row) => <tr key={rowKey(row)}>
          {columns.map(({ id, render }) => <td key={id}>{render(row)}</td>)}
        </tr>)}</tbody>
      </table>
    </div>
    <div className="space-y-3 md:hidden">
      {columns.some(({ compare }) => compare) && <div role="group" aria-label="Sắp xếp" className="flex flex-wrap gap-2">
        {columns.filter(({ compare }) => compare).map(({ id, label: heading }) => <Button key={id} variant="secondary"
          aria-pressed={sort?.id === id} onClick={() => order(id)}>
          {heading}{sort?.id === id && (sort.descending ? ' ↓' : ' ↑')}
        </Button>)}
      </div>}
      <ul className="space-y-3" aria-label={label}>{visible.map((row) => <li key={rowKey(row)} className="panel">
        <dl className="space-y-2">{columns.map(({ id, label: heading, render }) => <div key={id}>
          <dt className="text-xs font-semibold text-text-secondary">{heading}</dt><dd>{render(row)}</dd>
        </div>)}</dl>
      </li>)}</ul>
    </div>
    {pagination && <Pagination label={`Phân trang ${label}`} page={page} onPageChange={setPage} total={rows.length} pageSize={size} />}
  </section>
}
