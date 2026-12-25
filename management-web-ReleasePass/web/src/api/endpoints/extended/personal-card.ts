import { apiJson } from '@/api/client'
import { isMockMode } from '@/config/features'

export type PersonalCardFlow = 'connect' | 'change-pin'

// ASSUMPTION: Connect and PIN frames accept a registered card ID when a separate
// bridge operation bootstrap is unavailable. Mock operations are session-bound.
export function personalCardOperation(flow: PersonalCardFlow, id: string) {
  return isMockMode
    ? apiJson<{ id: string }>('/mock-bridge/personal-operations', { method: 'POST', json: { flow, id } })
    : Promise.resolve({ id })
}

