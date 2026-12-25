import { PinRecovery } from './PinRecovery'
import type { PinPurpose } from './pin-assistance'
export function AdminPinRecovery({ cardId, disabled = false, purpose = 'PIN_RESET' }: { cardId: string; disabled?: boolean; purpose?: PinPurpose }) {
  return <PinRecovery cardId={cardId} admin disabled={disabled} purpose={purpose} />
}
