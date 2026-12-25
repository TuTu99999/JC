import { useEffect, useRef, useState } from 'react'
import { isMockMode } from '@/config/features'
import { Button } from '@/components/ui/Button'
import { InlineFeedback } from '@/components/ui/InlineFeedback'
import { authorizeBridgeFrame } from '@/api/client'
import { readerRefreshEvent } from './CardServiceStatus'
import { useCardConnection } from './card-connection-context'

export type BridgeFlow = 'enroll' | 'sign' | 'submit-release' | 'revoke-approval' | 'change-pin' | 'profile-consent' | 'connect' | 'deploy' | 'reset-pin' | 'unlock-pin'
const statuses = ['ready', 'card_connected', 'completed', 'cancelled', 'failed', 'unknown'] as const
type BridgeStatus = (typeof statuses)[number]
export type BridgeEvent = {
  status: BridgeStatus | 'offline'
  card_id?: string
  owner_user_id?: string
  error_code?: string
  pin_retries_remaining?: number
  receipt_count?: number
  image_name?: string
  reader_name?: string
  card_state?: 'blank' | 'issued' | 'locked'
}

function frameUrl(flow: BridgeFlow, operationId: string, connectionOnly: boolean, compact: boolean) {
  const mock = import.meta.env.DEV && isMockMode
  const configured = import.meta.env.VITE_BRIDGE_ORIGIN || (mock ? window.location.origin : 'http://127.0.0.1:8766')
  try {
    const origin = new URL(configured).origin
    if (!/^https?:\/\//.test(origin) || (!mock && origin === window.location.origin)) return null
    if (!mock && !['http://127.0.0.1:8766', 'http://localhost:8766'].includes(origin)) return null
    const url = new URL(`${mock ? '/mock-bridge' : ''}/frame/${flow}`, origin)
    url.search = new URLSearchParams({ op: operationId, theme: 'releasepass' }).toString()
    if (connectionOnly) url.searchParams.set('purpose', 'connection')
    if (compact) url.searchParams.set('presentation', 'compact')
    return url
  } catch {
    return null
  }
}

type Props = {
  flow: BridgeFlow
  operationId: string
  onStatus: (event: BridgeEvent) => void
  reconcile: () => void
  allowReconnect?: boolean
  connectionOnly?: boolean
  compact?: boolean
  onAction?: (action: 'back' | 'reject') => void
}

export function BridgeFrame(props: Props) {
  return <FrameSession key={`${props.flow}:${props.operationId}`} {...props} />
}

function FrameSession({ flow, operationId, onStatus, reconcile, onAction, allowReconnect = true, connectionOnly = false, compact = false }: Props) {
  const { connection, updateConnection } = useCardConnection()
  const connectionRef = useRef(connection)
  useEffect(() => { connectionRef.current = connection }, [connection])
  const url = frameUrl(flow, operationId, connectionOnly, compact)
  const src = url?.href
  const origin = url?.origin
  const frame = useRef<HTMLIFrameElement>(null)
  const handlers = useRef({ onStatus, reconcile, onAction })
  const [height, setHeight] = useState(300)
  const [offline, setOffline] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const [listening, setListening] = useState(false)

  useEffect(() => { handlers.current = { onStatus, reconcile, onAction } }, [onStatus, reconcile, onAction])
  useEffect(() => {
    function markOffline() {
      setOffline(true)
      handlers.current.onStatus({ status: 'offline' })
    }
    if (!src) { markOffline(); return }
    let finished = false
    const timeout = window.setTimeout(markOffline, 8000)
    function receive(event: MessageEvent<unknown>) {
      if (finished || event.origin !== origin || !frame.current || event.source !== frame.current.contentWindow) return
      const data = event.data
      if (!data || typeof data !== 'object') return
      const message = data as Record<string, unknown>
      const { type, version, flow: incomingFlow, operation_id, status, card_id, owner_user_id, error_code, card_state } = message
      if (type === 'releasepass.bridge.action' && version === 1 && incomingFlow === flow && operation_id === operationId) {
        if (message.action === 'back' || message.action === 'reject') handlers.current.onAction?.(message.action)
        return
      }
      if (type === 'releasepass.bridge.resize' && version === 1 && incomingFlow === flow && operation_id === operationId) {
        if (typeof message.height === 'number' && Number.isFinite(message.height)) setHeight(Math.max(compact ? 80 : 180, Math.min(1200, Math.ceil(message.height))))
        return
      }
      if (type !== 'releasepass.bridge' || version !== 1 || incomingFlow !== flow || operation_id !== operationId
        || !statuses.includes(status as BridgeStatus)) return
      window.clearTimeout(timeout)
      if (status === 'ready' && !isMockMode && origin && frame.current?.contentWindow) {
        authorizeBridgeFrame(frame.current.contentWindow, origin, flow, operationId)
      }
      if (status === 'ready' && isMockMode && origin) {
        frame.current?.contentWindow?.postMessage({ type: 'releasepass.mock.connection', flow, operation_id: operationId,
          connected: connectionRef.current?.status === 'card_connected', card_id: connectionRef.current?.card_id,
          connect: connectionOnly }, origin)
      }
      setOffline(false)
      finished = status === 'completed' || status === 'unknown' || status === 'cancelled' || status === 'failed'
      const count = (value: unknown, max: number) =>
        typeof value === 'number' && Number.isInteger(value) && value >= 0 && value <= max ? value : undefined
      const next: BridgeEvent = {
        status: status as BridgeStatus,
        pin_retries_remaining: count(message.pin_retries_remaining, 3),
        receipt_count: count(message.receipt_count, 32),
        image_name: typeof message.image_name === 'string' ? message.image_name.split(/[\\/]/).at(-1) : undefined,
        reader_name: typeof message.reader_name === 'string' ? message.reader_name : undefined,
        card_id: typeof card_id === 'string' ? card_id : undefined,
        owner_user_id: typeof owner_user_id === 'string' ? owner_user_id : undefined,
        error_code: typeof error_code === 'string' ? error_code : undefined,
        card_state: card_state === 'blank' || card_state === 'issued' || card_state === 'locked' ? card_state : undefined,
      }
      updateConnection(next)
      handlers.current.onStatus(next)
      if (status === 'completed' || status === 'unknown') handlers.current.reconcile()
      if (status !== 'ready') window.dispatchEvent(new Event(readerRefreshEvent))
    }
    window.addEventListener('message', receive)
    setListening(true)
    return () => {
      window.clearTimeout(timeout)
      window.removeEventListener('message', receive)
      window.dispatchEvent(new Event(readerRefreshEvent))
    }
  }, [attempt, compact, connectionOnly, flow, operationId, origin, src, updateConnection])

  return <div className="space-y-2">
    {offline && <InlineFeedback state="warning">Dịch vụ thẻ offline</InlineFeedback>}
    {offline && allowReconnect && src && <Button variant="secondary" onClick={() => {
      setOffline(false)
      setAttempt(attempt + 1)
    }}>Kết nối lại dịch vụ thẻ</Button>}
    {listening && src && <iframe key={attempt} ref={frame} src={src} title="Dịch vụ thẻ ReleasePass"
      sandbox="allow-scripts allow-same-origin" referrerPolicy="origin" hidden={offline || connectionOnly}
      style={{ height }} className={compact ? 'w-full border-0 bg-transparent' : 'w-full rounded-panel border border-border bg-surface'} />}
  </div>
}
