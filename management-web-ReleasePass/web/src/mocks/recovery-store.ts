// Shared by the owner recovery handlers and the admin overview.
export type RecoveryRow = { purpose?: 'PIN_RESET' | 'PIN_UNLOCK'; id: string; card_id: string; owner_id: string; admin_id: string | null; reason: string; status: string; version: number; created_at: number; expires_at: number }
export const ownerRecoveries = new Map<string, RecoveryRow>()
