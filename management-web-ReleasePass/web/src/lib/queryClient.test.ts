import { describe, expect, it, vi } from 'vitest'
import { createQueryClient } from './queryClient'

describe('navigation cache', () => {
  it('reuses recent catalog data, isolates projects and clears data between sessions', async () => {
    const client = createQueryClient()
    const fetch = vi.fn(async () => ['member'])
    await client.fetchQuery({ queryKey: ['project-members', 'one'], queryFn: fetch })
    await client.fetchQuery({ queryKey: ['project-members', 'one'], queryFn: fetch })
    expect(fetch).toHaveBeenCalledTimes(1)
    await client.fetchQuery({ queryKey: ['project-members', 'two'], queryFn: fetch })
    expect(fetch).toHaveBeenCalledTimes(2)
    await client.invalidateQueries({ queryKey: ['project-members', 'one'] })
    await client.fetchQuery({ queryKey: ['project-members', 'one'], queryFn: fetch })
    expect(fetch).toHaveBeenCalledTimes(3)
    client.clear()
    expect(client.getQueryCache().getAll()).toHaveLength(0)
  })
  it('rechecks authorization, card state, freeze and verification instead of reusing a decision', async () => {
    const client = createQueryClient()
    for (const key of ['me', 'cards', 'release-control', 'verification', 'approval-group']) {
      const fetch = vi.fn(async () => 'current')
      await client.fetchQuery({ queryKey: [key], queryFn: fetch })
      await client.fetchQuery({ queryKey: [key], queryFn: fetch })
      expect(fetch).toHaveBeenCalledTimes(2)
    }
    client.clear()
  })
})
