import { Children, type ReactNode } from 'react'
import { PAGE_SIZE } from '@/lib/pagination'
import { Pagination } from './ui/Pagination'
import { usePagination } from '@/lib/usePagination'
import { ApiError } from '@/api/client'
import { formatEpochSeconds } from '@/lib/format'
import { ErrorBanner } from './ErrorBanner'
import { CopyControl, CopyId } from './ui/CopyId'
import { PageHeader } from './ui/PageHeader'
import { PageState } from './ui/PageState'
import { Skeleton } from './ui/Skeleton'

export { StatusBadge } from './ui/StatusBadge'
export { EmptyState } from './ui/EmptyState'
export { CopyControl as CopyField }

export function HashText({ hash, label = 'SHA-256' }: { hash: string | null; label?: string }) {
  if (!hash) return <span aria-label={`${label} chưa có`}>—</span>
  return <CopyId value={hash} label={label} />
}

export function EpochTime({ seconds }: { seconds: number | null }) {
  return seconds === null ? <span>—</span> : <time dateTime={new Date(seconds * 1000).toISOString()}>{formatEpochSeconds(seconds)}</time>
}

export function LoadingSkeleton() {
  return <Skeleton />
}

export function ReadError({ error }: { error: Error }) {
  return <div className="space-y-2">
    {error instanceof ApiError && error.status === 403 && <p className="font-semibold">403 — Không có quyền truy cập</p>}
    <ErrorBanner error={error} />
  </div>
}

export function QueryView<T>({ query, children }: {
  query: { data?: T; error: Error | null; isRefetching?: boolean }
  children: (data: T) => ReactNode
}) {
  const offline = query.error instanceof ApiError && query.error.code === 'BACKEND_UNAVAILABLE'
  if (query.error && (!offline || query.data === undefined)) return <ReadError error={query.error} />
  if (query.data === undefined) return <LoadingSkeleton />
  return <>
    {offline ? <PageState state="offline" /> : query.isRefetching ? <span className="sr-only" role="status">Đang cập nhật dữ liệu</span> : null}
    {children(query.data)}
  </>
}

export function ReadPage({ title, subtitle, children }: { title: string; subtitle?: string; children: ReactNode }) {
  return <div className="space-y-6">
    <PageHeader title={title} description={subtitle} />
    {children}
  </div>
}

export function ReadTable({ headings, children, label, pagination = true, resetKey = '' }: {
  headings: string[]; children: ReactNode; label: string; pagination?: boolean; resetKey?: string
}) {
  const rows = Children.toArray(children)
  const { page, setPage, visible } = usePagination(rows, resetKey, pagination ? PAGE_SIZE : Math.max(1, rows.length))
  return <div className="min-w-0 space-y-3"><div role="region" aria-label={label} tabIndex={0} className="relative overflow-x-auto rounded-panel border border-border bg-surface">
    <table aria-label={label} className="read-table w-full text-left text-sm">
      <thead className="bg-surface-subtle"><tr>{headings.map((heading) => <th key={heading} scope="col">{heading}</th>)}</tr></thead>
      <tbody className="divide-y divide-border">{visible}</tbody>
    </table>
  </div>{pagination && <Pagination label={`Phân trang ${label}`} page={page} onPageChange={setPage} total={rows.length} />}</div>
}
