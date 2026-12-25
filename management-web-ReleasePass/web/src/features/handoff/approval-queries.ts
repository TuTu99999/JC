import type { QueryClient } from '@tanstack/react-query'
import type { ReleaseRequest } from '@/types/phase-one'
import { pollAllowed } from './polling'

export const approvalPolling = {
  refetchInterval: ({ state }: { state: { error: Error | null } }) => pollAllowed(state.error) ? 5000 : false,
  refetchIntervalInBackground: false,
  refetchOnWindowFocus: ({ state }: { state: { error: Error | null } }) => pollAllowed(state.error),
  refetchOnReconnect: ({ state }: { state: { error: Error | null } }) => pollAllowed(state.error),
}

export async function refreshApprovals(client: QueryClient, request: ReleaseRequest) {
  await Promise.all([
    client.invalidateQueries({ queryKey: ['release-request', request.id] }),
    client.invalidateQueries({ queryKey: ['request-approvals', request.id] }),
    client.invalidateQueries({ queryKey: ['approval-group', request.id] }),
    client.invalidateQueries({ queryKey: ['verification', request.id] }),
    client.invalidateQueries({ queryKey: ['release-requests', request.project_id] }),
    client.invalidateQueries({ queryKey: ['project-history', request.project_id] }),
    client.invalidateQueries({ queryKey: ['approver-activity'] }),
  ])
}
