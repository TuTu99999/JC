import { useMutation } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import { personalCardOperation, type PersonalCardFlow } from '@/api/endpoints/extended/personal-card'
import { useSession } from '@/auth/session-context'
import { BridgeFrame, type BridgeEvent } from '@/bridge/BridgeFrame'
import { ErrorBanner } from '@/components/ErrorBanner'
import { Button } from '@/components/ui/Button'
import { InlineFeedback } from '@/components/ui/InlineFeedback'

export function PersonalCardFrame({ flow, id, label, onStatus, reconcile, autoOpen = false, connectionOnly = false }: {
  flow: PersonalCardFlow; id: string; label: string; onStatus?: (event: BridgeEvent) => void
  reconcile: (event: BridgeEvent) => void; autoOpen?: boolean
  connectionOnly?: boolean
}) {
  const { maintenance } = useSession()
  const [event, setEvent] = useState<BridgeEvent>()
  const autoStarted = useRef(false)
  const operation = useMutation({ mutationFn: () => personalCardOperation(flow, id), retry: false })
  const terminal = event && ['completed', 'unknown', 'failed', 'cancelled'].includes(event.status)
  const { mutate } = operation
  useEffect(() => {
    if (!autoOpen || autoStarted.current || maintenance) return
    autoStarted.current = true
    mutate()
  }, [autoOpen, maintenance, mutate])
  return <div className="space-y-2">
    {!operation.data && <Button disabled={!!maintenance} loading={operation.isPending} onClick={() => operation.mutate()}>{label}</Button>}
    {operation.error && <ErrorBanner error={operation.error} />}
    {operation.data && !terminal && <>
      <BridgeFrame flow={flow} compact connectionOnly={connectionOnly} operationId={operation.data.id} onStatus={(next) => {
        setEvent(next)
        onStatus?.(next)
        if (next.status === 'completed' || next.status === 'unknown') reconcile(next)
      }} reconcile={() => undefined} />
    </>}
    {event?.status === 'unknown' && <InlineFeedback state="warning">Chờ đối soát</InlineFeedback>}
    {event?.status === 'failed' && <InlineFeedback state="warning">{event.error_code ?? 'Thao tác thẻ thất bại.'}</InlineFeedback>}
    {event?.status === 'cancelled' && <InlineFeedback state="info">Đã hủy thao tác thẻ.</InlineFeedback>}
    {terminal && (flow === 'connect' || ['failed', 'cancelled'].includes(event.status)) &&
      <Button variant="secondary" disabled={!!maintenance} onClick={() => {
        setEvent(undefined)
        operation.mutate()
      }}>{label}</Button>}
  </div>
}

