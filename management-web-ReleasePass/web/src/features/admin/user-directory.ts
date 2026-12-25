import type { QueryClient } from '@tanstack/react-query'
import { adminApi } from '@/api/endpoints/admin'
import { PAGE_SIZE } from '@/lib/pagination'
import type { User } from '@/types/admin'

export type DirectoryRole = '' | 'ADMIN' | 'DEVELOPER' | 'APPROVER'

export const userDetailQuery = (id: string) => ({
  queryKey: ['admin-user', id],
  queryFn: ({ signal }: { signal: AbortSignal }) => adminApi.user(id, signal),
  staleTime: 30_000,
})

/** The existing API pages users, but does not expose a server-side role filter. */
export async function directoryPage(client: QueryClient, params: URLSearchParams, role: DirectoryRole,
  page: number, signal: AbortSignal): Promise<{ items: User[]; hasNext: boolean }> {
  if (!role) {
    const items = await adminApi.users(signal, new URLSearchParams({ ...Object.fromEntries(params),
      limit: String(PAGE_SIZE + 1), offset: String(page * PAGE_SIZE) }))
    return { items: items.slice(0, PAGE_SIZE), hasNext: items.length > PAGE_SIZE }
  }
  // Scan only until this page plus one matching item; never filter just the visible page.
  // Cached details are shared with the profile and rows. Limit concurrent detail reads.
  const matches: User[] = []
  const needed = (page + 1) * PAGE_SIZE + 1
  for (let offset = 0; matches.length < needed; offset += 100) {
    signal.throwIfAborted()
    const batchParams = new URLSearchParams({ ...Object.fromEntries(params), limit: '100', offset: String(offset) })
    const batch = await client.fetchQuery({ queryKey: ['admin-users', 'scan', batchParams.toString()],
      queryFn: ({ signal: querySignal }) => adminApi.users(querySignal, batchParams) })
    signal.throwIfAborted()
    for (let index = 0; index < batch.length && matches.length < needed; index += 4) {
      signal.throwIfAborted()
      const chunk = batch.slice(index, index + 4)
      const accepted = role === 'ADMIN' ? chunk.map((user) => user.is_admin)
        : await Promise.all(chunk.map(async (user) => {
          const detail = await client.fetchQuery(userDetailQuery(user.id))
          return detail.memberships.some((membership) => membership.role === role)
        }))
      chunk.forEach((user, item) => { if (accepted[item]) matches.push(user) })
    }
    if (batch.length < 100) break
  }
  return { items: matches.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE), hasNext: matches.length > (page + 1) * PAGE_SIZE }
}
