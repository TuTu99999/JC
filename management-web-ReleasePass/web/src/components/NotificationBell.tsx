import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Bell } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { apiJson, apiRequest } from '@/api/client'
import { ErrorBanner } from './ErrorBanner'
import { EpochTime } from './ReadUI'
import { Button } from './ui/Button'

type Item = { id: string; title: string; message: string; href: string; created_at: number; read_at: number | null }
type Page = { items: Item[]; unread_count: number; has_more: boolean }

export function NotificationBell() {
  const [open, setOpen] = useState(false)
  const [page, setPage] = useState(0)
  const cache = useQueryClient()
  const notifications = useQuery({ queryKey: ['notifications', page],
    queryFn: ({ signal }) => apiJson<Page>(`/notifications?offset=${page * 10}`, { signal }),
    refetchInterval: 30_000, refetchIntervalInBackground: false })
  const read = useMutation({ mutationFn: (id: string) => apiRequest(`/notifications/${id}/read`, { method: 'POST' }),
    onSuccess: () => { void cache.invalidateQueries({ queryKey: ['notifications'] }) } })
  return <div className="relative shrink-0">
    <Button variant="ghost" aria-label="Thông báo" aria-expanded={open} onClick={() => setOpen(!open)}>
      <Bell size={20} aria-hidden="true" />{!!notifications.data?.unread_count && <span className="rounded-full bg-primary px-1.5 text-xs text-white">{notifications.data.unread_count}</span>}
    </Button>
    {open && <section aria-label="Danh sách thông báo" className="absolute right-0 z-30 mt-2 flex max-h-[min(36rem,calc(100vh-6rem))] w-80 max-w-[85vw] flex-col rounded-panel border border-border bg-surface p-4 shadow-lg">
      <h2 className="mb-3 shrink-0 font-semibold">Thông báo</h2>
      {(notifications.error || read.error) && <ErrorBanner error={notifications.error || read.error} />}
      {notifications.isPending ? <p>Đang tải…</p> : !notifications.data?.items.length ? <p>Chưa có thông báo.</p> : <ul className="-mx-1 min-h-0 flex-1 divide-y divide-border overflow-y-auto px-1">
        {notifications.data.items.map((item) => <li key={item.id} className="py-3">
          <Link to={item.href} className="block space-y-1" onClick={() => { read.mutate(item.id); setOpen(false) }}>
            <p className={item.read_at ? 'font-medium' : 'font-bold text-primary'}>{item.title}</p><p className="text-sm text-text-secondary">{item.message}</p>
            <p className="text-xs text-text-muted"><EpochTime seconds={item.created_at} /></p>
          </Link>
        </li>)}
      </ul>}
      <div className="mt-3 flex shrink-0 items-center justify-between border-t border-border pt-3"><Button variant="ghost" disabled={!page} onClick={() => setPage(page - 1)}>Trước</Button>
        <span className="text-sm text-text-secondary">Trang {page + 1}</span><Button variant="ghost" disabled={!notifications.data?.has_more} onClick={() => setPage(page + 1)}>Sau</Button></div>
    </section>}
  </div>
}
