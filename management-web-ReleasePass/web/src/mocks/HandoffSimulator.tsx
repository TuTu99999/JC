import { ApiError } from '@/api/client'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { apiRequest } from '@/api/client'
import { useSession } from '@/auth/session-context'
import { ErrorBanner } from '@/components/ErrorBanner'
export default function HandoffSimulator({ id, label }: { id: string; label: string }) {
  const { maintenance } = useSession()
  const client = useQueryClient()
  const mutation = useMutation({
    onSettled: () => void client.invalidateQueries({ queryKey: ['deployment', id] }),
    onError: (error) => {
      if (error instanceof ApiError && error.code === 'PROJECT_FROZEN') {
        void client.invalidateQueries({ queryKey: ['release-control'] })
      }
    },
    mutationFn: () => apiRequest(`/mock/handoff/run/${encodeURIComponent(id)}`, { method: 'POST' }),
  })
  return <div className="space-y-2 border-t border-emerald-200 pt-3">
    <button type="button" className="read-button" disabled={mutation.isPending || mutation.isSuccess || !!maintenance}
      onClick={() => mutation.mutate()}>{label}</button>
    {mutation.isSuccess && <p role="status" className="text-sm">Đã gửi mô phỏng. Đang chờ API cập nhật.</p>}
    {mutation.error && <ErrorBanner error={mutation.error} />}
  </div>
}
