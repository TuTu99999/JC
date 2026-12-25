import { useQuery } from '@tanstack/react-query'
import { authApi } from '@/api/endpoints/phase-one'
import { useSession } from './session-context'

export function useMe() {
  const { signedIn } = useSession()
  return useQuery({ queryKey: ['me'], queryFn: ({ signal }) => authApi.me(signal), enabled: signedIn })
}
