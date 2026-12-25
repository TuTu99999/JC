import type { components } from './generated/api'

type Schemas = components['schemas']

export type Profile = Schemas['ProfileView']
export type Transaction = Schemas['TransactionView']
export type Comparison = Schemas['Comparison']
export type Check = Schemas['Check']
export type Verification = Schemas['Verification']
export type ApprovalPolicy = Schemas['ApprovalPolicyView']
export type ApprovalGroup = Schemas['ApprovalGroupView']
export type ReleaseControl = Schemas['ReleaseControlView']

export const grantLabels = {
  PENDING_ACCEPTANCE: 'Chờ nhận', CLAIMING: 'Đang nhận', ACCEPTED: 'Đã nhận',
  PENDING_RECONCILIATION: 'Chờ đối soát', EXPIRED: 'Hết hạn', CANCELLED: 'Đã hủy',
} as const

export const verificationLabels = {
  signature_valid: 'Chữ ký ECDSA', descriptor_matches_request: 'Descriptor khớp yêu cầu',
  artifact_hash_valid: 'SHA-256 của APK', quorum_met: 'Đủ số người duyệt',
  card_key_pin_valid: 'Thẻ, khóa, PIN và quyền', approval_status: 'Hiệu lực lượt duyệt',
  project_frozen: 'Khóa phát hành',
}
