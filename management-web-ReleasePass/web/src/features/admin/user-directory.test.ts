import { QueryClient } from '@tanstack/react-query'
import { afterEach, expect, it, vi } from 'vitest'
import { adminApi } from '@/api/endpoints/admin'
import type { User, UserDetail } from '@/types/admin'
import { directoryPage } from './user-directory'

afterEach(() => vi.restoreAllMocks())

it('filters by real memberships beyond the first server page, including disabled accounts', async () => {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const users: User[] = Array.from({ length: 105 }, (_, index) => ({
    id: String(index), username: `user-${index}`, active: index !== 104, is_admin: false, archived_at: null,
  }))
  const list = vi.spyOn(adminApi, 'users').mockImplementation(async (_, params = new URLSearchParams()) => {
    const offset = Number(params.get('offset'))
    return users.slice(offset, offset + Number(params.get('limit')))
  })
  vi.spyOn(adminApi, 'user').mockImplementation(async (id): Promise<UserDetail> => ({
    ...users[Number(id)], has_active_card: false,
    memberships: id === '104' ? [{ project_id: 'p1', project_name: 'Project One', role: 'DEVELOPER' }] : [],
  }))
  try {
    const result = await directoryPage(client, new URLSearchParams(), 'DEVELOPER', 0, new AbortController().signal)
    expect(result.items.map(({ id }) => id)).toEqual(['104'])
    expect(result.items[0].active).toBe(false)
    expect(result.hasNext).toBe(false)
    expect(list).toHaveBeenCalledTimes(2)
  } finally { client.clear() }
})

it('switching role filters does not abort the shared catalog needed by the new filter', async () => {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  let release!: (items: User[]) => void
  const catalog = new Promise<User[]>((resolve) => { release = resolve })
  const list = vi.spyOn(adminApi, 'users').mockImplementation(async (signal) => {
    signal.throwIfAborted()
    return catalog
  })
  const user: UserDetail = { id: 'one', username: 'owner', active: true, is_admin: false, archived_at: null,
    has_active_card: false, memberships: [{ project_id: 'p1', project_name: 'One', role: 'APPROVER' }] }
  vi.spyOn(adminApi, 'user').mockResolvedValue(user)
  const old = new AbortController()
  try {
    const discarded = directoryPage(client, new URLSearchParams(), 'DEVELOPER', 0, old.signal).catch((error: Error) => error.name)
    const current = directoryPage(client, new URLSearchParams(), 'APPROVER', 0, new AbortController().signal)
    old.abort()
    release([user])
    expect(await discarded).toBe('AbortError')
    expect((await current).items.map(({ id }) => id)).toEqual(['one'])
    expect(list).toHaveBeenCalledTimes(1)
  } finally { client.clear() }
})
