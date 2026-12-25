import { useQuery, type QueryClient } from '@tanstack/react-query'
import { ApiError } from '@/api/client'
import { extendedApi } from '@/api/endpoints/phase-six'
import { features } from '@/config/features'
import { pollAllowed } from '@/features/handoff/polling'

export function useReleaseControl(projectId?: string) {
  return useQuery({
    queryKey: ['release-control', projectId], enabled: features.releaseFreeze && !!projectId,
    queryFn: ({ signal }) => extendedApi.control(projectId!, signal),
    refetchInterval: ({ state }) => pollAllowed(state.error) ? 5000 : false, refetchIntervalInBackground: false,
  })
}

export function useApprovalPolicy(projectId: string) {
  return useQuery({ queryKey: ['approval-policy', projectId], enabled: features.dualApproval,
    queryFn: ({ signal }) => extendedApi.policy(projectId, signal) })
}

export function refreshOnFreeze(error: unknown, client: QueryClient, project: string) {
  if (error instanceof ApiError && error.code === 'PROJECT_FROZEN') {
    void client.invalidateQueries({ queryKey: ['release-control', project] })
  }
}
