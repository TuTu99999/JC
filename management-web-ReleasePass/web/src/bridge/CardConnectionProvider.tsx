import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import { authorizeBridgeFrame } from '@/api/client'
import { isMockMode } from '@/config/features'
import type { BridgeEvent } from './BridgeFrame'
import { readerRefreshEvent } from './CardServiceStatus'
import { CardConnectionContext } from './card-connection-context'
import { releaseCardSessionEvent, type CardSessionEnd } from './card-session-lifecycle'

const disconnectEvent = 'releasepass:card-disconnect'

// This component lives above route pages. It owns only connection state, never PIN.
export function CardConnectionProvider({ enabled, children }: { enabled: boolean; children: ReactNode }) {
  const [connection, setConnection] = useState<BridgeEvent>()
  const updateConnection = useCallback((event: BridgeEvent | undefined) => {
    if (event?.status === 'card_connected') setConnection((previous) => ({
      ...(previous?.card_id === event.card_id ? previous : {}),
      ...Object.fromEntries(Object.entries(event).filter(([, value]) => value !== undefined)),
      status: 'card_connected',
    }))
    else if (event?.status === 'completed' && event.card_id) setConnection((previous) => previous?.card_id === event.card_id
      ? { ...previous, ...Object.fromEntries(Object.entries(event).filter(([, value]) => value !== undefined)), status: 'card_connected' }
      : previous)
    else if (!event || event.status === 'cancelled' || event.status === 'offline') setConnection(undefined)
  }, [])
  const disconnect = useCallback(() => {
    if (isMockMode) setConnection(undefined)
    else window.dispatchEvent(new Event(disconnectEvent))
  }, [])
  return <CardConnectionContext.Provider value={{ connection, updateConnection, disconnect }}>
    {enabled && !isMockMode && <ConnectionLifetime updateConnection={updateConnection} />}
    {children}
  </CardConnectionContext.Provider>
}

function ConnectionLifetime({ updateConnection }: { updateConnection: (event: BridgeEvent | undefined) => void }) {
  const [operationId] = useState(() => crypto.randomUUID())
  const frame = useRef<HTMLIFrameElement>(null)
  const configured = import.meta.env.VITE_BRIDGE_ORIGIN || 'http://127.0.0.1:8766'
  const origin = ['http://127.0.0.1:8766', 'http://localhost:8766'].includes(configured) ? configured : undefined
  useEffect(() => {
    if (!origin) return
    const target = frame.current?.contentWindow
    const send = (type: string) => {
      try { target?.postMessage({ type, version: 1, flow: 'session', operation_id: operationId }, origin) }
      catch { /* Logout waits briefly for release; an already removed frame cannot receive. */ }
    }
    const pendingReleases = new Set<() => void>()
    function receive(event: MessageEvent<unknown>) {
      if (event.origin !== origin || event.source !== target || !event.data || typeof event.data !== 'object') return
      const data = event.data as Record<string, unknown>
      if (data.type !== 'releasepass.card-session' || data.version !== 1 || data.flow !== 'session' || data.operation_id !== operationId) return
      if (data.kind === 'ready' && target) authorizeBridgeFrame(target, origin!, 'session', operationId)
      else if (data.kind === 'released') {
        updateConnection(undefined)
        for (const complete of pendingReleases) complete()
        pendingReleases.clear()
      }
      else if (data.kind === 'snapshot' && typeof data.connected === 'boolean') {
        if (!data.connected) updateConnection(undefined)
        else updateConnection({ status: 'card_connected',
          card_id: typeof data.card_id === 'string' ? data.card_id : undefined,
          owner_user_id: typeof data.owner_user_id === 'string' ? data.owner_user_id : undefined,
          reader_name: typeof data.reader_name === 'string' ? data.reader_name : undefined })
      } else if (data.kind === 'offline') updateConnection(undefined)
    }
    const refresh = () => send('releasepass.card-session.refresh')
    const disconnect = () => send('releasepass.card-session.disconnect')
    const endSession = (event: Event) => {
      const request = (event as CustomEvent<CardSessionEnd>).detail
      if (!target || !request) return
      request.handled = true
      pendingReleases.add(request.complete)
      send('releasepass.card-session.release')
    }
    window.addEventListener('message', receive)
    window.addEventListener(readerRefreshEvent, refresh)
    window.addEventListener(disconnectEvent, disconnect)
    window.addEventListener(releaseCardSessionEvent, endSession)
    return () => {
      // Unmount, navigation and reload do not mean the login ended.
      for (const complete of pendingReleases) complete()
      window.removeEventListener('message', receive)
      window.removeEventListener(readerRefreshEvent, refresh)
      window.removeEventListener(disconnectEvent, disconnect)
      window.removeEventListener(releaseCardSessionEvent, endSession)
    }
  }, [operationId, origin, updateConnection])
  return origin ? <iframe ref={frame} src={`${origin}/frame/session?op=${operationId}`} title="Phiên kết nối thẻ" hidden
    sandbox="allow-scripts allow-same-origin" referrerPolicy="origin" /> : null
}
