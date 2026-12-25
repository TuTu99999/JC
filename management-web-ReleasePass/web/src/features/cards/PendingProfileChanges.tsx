import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { cardsApi } from '@/api/endpoints/cards'
import { EpochTime, QueryView } from '@/components/ReadUI'
import { Pagination } from '@/components/ui/Pagination'
import { usePagination } from '@/lib/usePagination'
import { pollAllowed } from '@/features/handoff/polling'

export function PendingProfileChanges({ cardId }: { cardId: string }) {
  const pending = useQuery({
    queryKey: ['pending-profile-changes', cardId],
    queryFn: ({ signal }) => cardsApi.pendingChanges(cardId, signal),
    gcTime: 0,
    refetchInterval: ({ state }) => pollAllowed(state.error) ? 10000 : false,
    refetchIntervalInBackground: false,
  })
  const items = pending.data ?? []
  const { page, setPage, visible } = usePagination(items, cardId)
  return <QueryView query={pending}>{(changes) => changes.length > 0 &&
    <section className="panel space-y-4" aria-label="Cập nhật hồ sơ chờ xác nhận">
      <h2 className="section-title">Cập nhật hồ sơ chờ xác nhận</h2>
      <p className="text-sm text-text-secondary">Xác nhận bằng PIN để ghi thay đổi lên thẻ.</p>
      <ul className="divide-y divide-border">{visible.map((change) => <li key={change.id}
        className="flex flex-wrap items-center justify-between gap-3 py-3">
        <span className="text-sm">Hạn xác nhận <EpochTime seconds={change.expires_at} /></span>
        <Link className="read-button" to={`/my-card/profile?change=${encodeURIComponent(change.id)}`}>Xem và xác nhận</Link>
      </li>)}</ul>
      <Pagination label="Phân trang cập nhật hồ sơ" page={page} onPageChange={setPage} total={changes.length} />
    </section>}
  </QueryView>
}
