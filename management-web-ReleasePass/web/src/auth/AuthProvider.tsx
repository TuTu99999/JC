import { useQueryClient } from '@tanstack/react-query'
import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import { ApiError, observeApiErrors, setAccessToken } from '@/api/client'
import { authApi } from '@/api/endpoints/phase-one'
import { SessionContext } from './session-context'
import { memorySession } from './session-memory'
import { releaseCardSession } from '@/bridge/card-session-lifecycle'

export function AuthProvider({ children }: { children: ReactNode }) {
  const cache = useQueryClient()
  const [signedIn, setSignedIn] = useState(() => !!memorySession.token && memorySession.expiresAt > Date.now())
  const [restoring, setRestoring] = useState(!signedIn)
  const [restoreError, setRestoreError] = useState<ApiError | null>(null)
  const [restoreAttempt, setRestoreAttempt] = useState(0)
  const generation = useRef(0)
  const [sessionError, setSessionError] = useState<ApiError | null>(null)
  const [maintenance, setMaintenance] = useState<{ error: ApiError; until: number } | null>(null)
  const expiresAt = useRef(memorySession.expiresAt)

  const clear = useCallback(async (error: ApiError | null) => {
    const attempt = ++generation.current
    const released = releaseCardSession()
    setAccessToken(null)
    expiresAt.current = 0
    void cache.cancelQueries()
    await released
    if (attempt !== generation.current) return
    cache.clear()
    setSessionError(error)
    setSignedIn(false)
    setRestoring(false)
    setRestoreError(null)
  }, [cache])

  useEffect(() => {
    if (memorySession.token && memorySession.expiresAt > Date.now()) return
    let active = true
    const attempt = ++generation.current
    setAccessToken(null)
    setRestoring(true)
    setRestoreError(null)
    void authApi.restore().then((response) => {
      if (!active || attempt !== generation.current) return
      expiresAt.current = response.expires_at * 1000
      if (expiresAt.current <= Date.now()) { clear(null); return }
      memorySession.expiresAt = expiresAt.current
      setAccessToken(response.token)
      setSessionError(null)
      setSignedIn(true)
    }).catch((error: unknown) => {
      if (!active || attempt !== generation.current) return
      if (error instanceof ApiError && error.status === 401) clear(null)
      else setRestoreError(error instanceof ApiError ? error : new ApiError(0, 'BACKEND_UNAVAILABLE', 'Không thể khôi phục phiên.'))
    }).finally(() => {
      if (active && attempt === generation.current) setRestoring(false)
    })
    return () => { active = false }
  }, [restoreAttempt, clear])

  useEffect(() => observeApiErrors((error, hasSession) => {
    if (error.status === 401 && hasSession) clear(error)
    if (error.status === 503 && error.code === 'BACKUP_IN_PROGRESS') {
      setMaintenance({ error, until: Date.now() + (error.retryAfter ?? 60) * 1000 })
    }
  }), [clear])

  useEffect(() => {
    if (!maintenance) return
    const timer = window.setTimeout(() => setMaintenance(null), Math.max(0, maintenance.until - Date.now()))
    return () => window.clearTimeout(timer)
  }, [maintenance])

  useEffect(() => {
    if (!signedIn) return
    const timer = window.setTimeout(() => clear(new ApiError(401, 'AUTH_INVALID', 'Phiên đã hết hạn.')),
      Math.max(0, expiresAt.current - Date.now()))
    return () => window.clearTimeout(timer)
  }, [signedIn, clear])

  async function login(username: string, password: string) {
    if (maintenance && maintenance.until > Date.now()) throw maintenance.error
    const response = await authApi.login(username, password)
    generation.current++
    cache.clear()
    expiresAt.current = response.expires_at * 1000
    memorySession.expiresAt = expiresAt.current
    setAccessToken(response.token)
    setSessionError(null)
    setSignedIn(true)
    setRestoring(false)
    setRestoreError(null)
  }

  async function logout() {
    try {
      await authApi.logout()
    } catch (error) {
      if (!(error instanceof ApiError)) throw error
    } finally {
      await clear(null)
    }
  }

  return (
    <SessionContext.Provider value={{
      signedIn, sessionError, maintenance: maintenance?.error ?? null,
      maintenanceUntil: maintenance?.until ?? 0, login, logout, restoring, restoreError,
      retryRestore: () => setRestoreAttempt((value) => value + 1),
    }}>
      {children}
    </SessionContext.Provider>
  )
}
