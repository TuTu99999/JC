import { useQuery } from '@tanstack/react-query'
import { adminApi } from '@/api/endpoints/admin'

export function useWorkSummary(projectId: string) {
  return useQuery({
    queryKey: ['work-summary', projectId],
    queryFn: ({ signal }) => adminApi.workSummary(projectId, signal),
    enabled: !!projectId,
  })
}
