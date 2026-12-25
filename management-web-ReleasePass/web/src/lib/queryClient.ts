import { QueryClient } from '@tanstack/react-query'

// Memory only. Logout cancels requests and clears this cache in AuthProvider.
export function createQueryClient() {
  const client = new QueryClient({ defaultOptions: { queries: {
    retry: false, staleTime: 30_000, gcTime: 5 * 60_000,
    refetchIntervalInBackground: false, refetchOnWindowFocus: false,
  } } })
  for (const key of ['projects', 'project-members', 'environments', 'devices', 'runners', 'apk-policy']) {
    client.setQueryDefaults([key], { staleTime: 30_000 })
  }
  // Authorization, live controls and decision checks must refresh on entry.
  for (const key of ['me', 'backend-health', 'release-control', 'approval-policy', 'verification', 'challenge', 'cards', 'admin-card', 'my-card', 'my-cards', 'signing-cards', 'approval-group', 'request-approvals', 'release-request', 'job', 'deployment']) {
    client.setQueryDefaults([key], { staleTime: 0, refetchOnWindowFocus: true })
  }
  return client
}
