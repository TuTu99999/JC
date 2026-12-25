import { createContext, useContext } from 'react'
import type { ApiError } from '@/api/client'

export type Session = {
  signedIn: boolean
  restoring?: boolean
  restoreError?: ApiError | null
  retryRestore?: () => void
  sessionError: ApiError | null
  maintenance: ApiError | null
  maintenanceUntil: number
  login: (username: string, password: string) => Promise<void>
  logout: () => Promise<void>
}

export const SessionContext = createContext<Session | null>(null)

export function useSession(): Session {
  const session = useContext(SessionContext)
  if (!session) throw new Error('Missing AuthProvider')
  return session
}
