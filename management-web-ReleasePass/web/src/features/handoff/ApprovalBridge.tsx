import { useEffect, useState } from 'react'
import { CheckCircle2, CreditCard } from 'lucide-react'
import { getErrorGuidance } from '@/api/errors'
import { BridgeFrame, type BridgeEvent } from '@/bridge/BridgeFrame'
import type { SigningChallenge } from '@/api/endpoints/handoff'

export function ApprovalBridge({ challenge, ownerName, ownerNameFor, onReconcile, onStale, onBack, onReject, onAvailability }: {
  challenge: SigningChallenge; ownerName: string; ownerNameFor: (id: string) => string | undefined
  onReconcile: () => void; onStale?: (code: string) => void
  onBack?: () => void; onReject?: () => void; onAvailability?: (available: boolean) => void
}) {
  const [event, setEvent] = useState<BridgeEvent>()
  const wrongOwner = event?.error_code === 'CARD_OWNER_MISMATCH' ||
    (!!event?.owner_user_id && event.owner_user_id !== challenge.descriptor.approver_user_id)
  const wrongCard = !!event?.card_id && event.card_id !== challenge.card_id
  const terminal = wrongOwner || wrongCard || event?.card_state === 'locked'
    || ['completed', 'unknown', 'cancelled', 'failed'].includes(event?.status ?? '')
  const code = event?.error_code
  const guidance = code && getErrorGuidance(code)
  const connectedName = wrongOwner && event?.owner_user_id ? ownerNameFor(event.owner_user_id) : undefined
  const available = !terminal && event?.status === 'card_connected'
  useEffect(() => {
    onAvailability?.(available)
    return () => onAvailability?.(false)
  }, [available, onAvailability])

  return <div className="space-y-2">
    {onBack && available && <section className="mb-5 flex flex-wrap items-center gap-3 rounded-xl bg-primary/10 p-4" aria-label="Thẻ ký duyệt">
      <CreditCard size={28} className="shrink-0 text-primary" aria-hidden="true" />
      <div className="min-w-0 flex-1"><p className="font-semibold">{ownerName}</p><p className="break-all font-mono text-xs text-muted-foreground" title={event.card_id} aria-label={`Card ID ${event.card_id}`}>
        {event.card_id && event.card_id.length > 20 ? `${event.card_id.slice(0, 8)}…${event.card_id.slice(-6)}` : event.card_id}
      </p></div>
      <span className="inline-flex items-center gap-1 text-sm font-medium text-success"><CheckCircle2 size={16} aria-hidden="true" />Đã kết nối</span>
    </section>}
    {!terminal && <BridgeFrame flow={challenge.action === 'REVOKE_APPROVAL' ? 'revoke-approval' : 'sign'}
      compact={!!onBack} onAction={(action) => action === 'back' ? onBack?.() : onReject?.()}
      operationId={challenge.id} reconcile={onReconcile} onStatus={(next) => {
        setEvent(next)
        if (next.error_code && ['CHALLENGE_EXPIRED', 'COMPARISON_STALE', 'VERSION_CONFLICT', 'APPROVAL_GROUP_INVALID'].includes(next.error_code)) {
          onStale?.(next.error_code)
        }
      }} />}
    {wrongOwner ? <p role="alert" className="text-destructive">Thẻ sai chủ{connectedName ? ` · ${connectedName}` : ''}. Hãy kết nối thẻ của {ownerName}.</p>
      : wrongCard ? <p role="alert" className="text-destructive">Thẻ đang kết nối khác thẻ của phiên ký.</p>
        : event?.card_state === 'locked' || code === 'CARD_LOCKED' ? <p role="alert" className="text-destructive">Thẻ đang bị khóa.</p>
          : guidance && <p role="alert" className="text-destructive">{guidance.message} {guidance.action} <code>{code}</code></p>}
    {!code && event?.status === 'cancelled' && <p role="status">Đã đóng thao tác thẻ.</p>}
    {!code && event?.status === 'failed' && <p role="alert">Thao tác thẻ chưa hoàn tất.</p>}
    {!onBack && !terminal && event?.status === 'card_connected' && <p role="status">Đã kết nối thẻ của {ownerName}.</p>}
  </div>
}
