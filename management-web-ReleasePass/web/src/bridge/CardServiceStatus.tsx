import { useEffect, useRef, useState } from 'react'
import { authorizeBridgeFrame } from '@/api/client'
import { isMockMode } from '@/config/features'
import { CardServiceChip, type ReaderState, type ServiceState } from '@/components/ui/CardServiceChip'

export const readerRefreshEvent = 'releasepass:reader-refresh'
const readers = ['available', 'connected', 'missing', 'busy', 'error', 'unknown'] as const

export function CardServiceStatus({ backend }: { backend: ServiceState }) {
  const [operationId] = useState(() => crypto.randomUUID())
  const frame = useRef<HTMLIFrameElement>(null)
  const [status, setStatus] = useState<{ bridge: ServiceState; reader: ReaderState; readerName?: string }>({ bridge: 'unknown', reader: 'unknown' })
  const mock = import.meta.env.DEV && isMockMode
  const configured = import.meta.env.VITE_BRIDGE_ORIGIN || 'http://127.0.0.1:8766'
  const origin = mock ? window.location.origin
    : ['http://127.0.0.1:8766', 'http://localhost:8766'].includes(configured) ? configured : undefined
  const src = origin && `${origin}${mock ? '/mock-bridge' : ''}/frame/status?op=${operationId}`

  useEffect(() => {
    let lastResponse = Date.now()
    function refresh() {
      if (!origin) return
      frame.current?.contentWindow?.postMessage({ type: 'releasepass.card-service.refresh', version: 1, flow: 'status', operation_id: operationId }, origin)
    }
    function receive(event: MessageEvent<unknown>) {
      if (!origin || event.origin !== origin || event.source !== frame.current?.contentWindow) return
      if (!event.data || typeof event.data !== 'object') return
      const data = event.data as Record<string, unknown>
      if (data.type !== 'releasepass.card-service' || data.version !== 1 || data.flow !== 'status' || data.operation_id !== operationId) return
      if (data.kind === 'ready') {
        if (!mock && frame.current?.contentWindow) authorizeBridgeFrame(frame.current.contentWindow, origin, 'status', operationId)
        else refresh()
      } else if (data.kind === 'snapshot' && ['online', 'offline'].includes(String(data.bridge)) && readers.includes(data.reader as typeof readers[number])) {
        lastResponse = Date.now()
        setStatus({ bridge: data.bridge as ServiceState, reader: data.reader as ReaderState,
          readerName: typeof data.reader_name === 'string' ? data.reader_name.slice(0, 160) : undefined })
      }
    }
    function visible() { if (!document.hidden) { lastResponse = Date.now(); refresh() } }
    const watchdog = window.setInterval(() => {
      if (!document.hidden && Date.now() - lastResponse > 20_000) setStatus({ bridge: 'offline', reader: 'unknown' })
    }, 2000)
    window.addEventListener('message', receive)
    window.addEventListener(readerRefreshEvent, refresh)
    document.addEventListener('visibilitychange', visible)
    return () => {
      window.clearInterval(watchdog)
      window.removeEventListener('message', receive)
      window.removeEventListener(readerRefreshEvent, refresh)
      document.removeEventListener('visibilitychange', visible)
    }
  }, [mock, operationId, origin])

  return <>
    {src && <iframe ref={frame} src={src} title="Trạng thái dịch vụ thẻ" hidden sandbox="allow-scripts allow-same-origin" referrerPolicy="origin" />}
    <CardServiceChip backend={backend} bridge={status.bridge} reader={status.reader} readerName={status.readerName} mock={mock} />
  </>
}
