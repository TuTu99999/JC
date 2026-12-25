import { useQuery } from '@tanstack/react-query'
import { readApi } from '@/api/endpoints/phase-two'
import { features } from '@/config/features'

export function useProjectMembers(projectId: string) {
  const { data } = useQuery({
    queryKey: ['project-members', projectId],
    queryFn: ({ signal }) => readApi.members(projectId, signal),
    enabled: features.members,
  })

  return (id: string | null) => {
    if (id === null) return '—'
    const member = data?.find((item) => item.id === id)
    return member?.display_name ?? member?.username ?? id
  }
}
