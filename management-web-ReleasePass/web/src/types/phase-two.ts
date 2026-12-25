import type { components } from './generated/api'

type Schemas = components['schemas']

export type Artifact = Schemas['ArtifactView']
export type Member = Schemas['MemberView']
export type ApprovalRecord = Schemas['ApprovalView']
export type Revocation = Schemas['RevocationView']
export type History = Schemas['History']
export type Receipt = Schemas['ReceiptView']
export type ReceiptPage = Schemas['ReceiptPage']
