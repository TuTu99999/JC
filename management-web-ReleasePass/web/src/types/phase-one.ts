import type { components } from './generated/api'

type Schemas = components['schemas']

export type Role = Schemas['Role']
export type Membership = Schemas['MembershipView']
export type Me = Schemas['MeView']
export type Project = Schemas['ProjectView']
export type LoginResponse = Schemas['LoginResult']
export type Environment = Schemas['EnvironmentView']
export type Device = Schemas['DeviceView']
export type RequestStatus = Schemas['RequestStatus']
export type ReleaseRequest = Schemas['ReleaseView']
export type Approval = Schemas['ApprovalView']
export type Job = Schemas['DeploymentView']
export type DeviceDeployments = Schemas['DeviceDeployments']
export type Card = Schemas['CardView']

export const requestLabels = {
  DRAFT: 'Bản nháp',
  PENDING_APPROVAL: 'Chờ duyệt',
  PARTIALLY_APPROVED: 'Duyệt một phần',
  APPROVED: 'Đã duyệt',
  REJECTED: 'Từ chối',
  WITHDRAWN: 'Đã rút',
} as const

export const jobLabels = {
  PREPARED: 'Đã chuẩn bị', STARTED: 'Đang triển khai', SUCCEEDED: 'Thành công',
  FAILED: 'Thất bại', UNKNOWN: 'Cần đối soát', CANCELLED: 'Đã hủy',
} as const
