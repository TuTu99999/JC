import { AlertCircle, CheckCircle2, Clock, Info } from 'lucide-react'
import { jobLabels, requestLabels } from '@/types/phase-one'
import { grantLabels } from '@/types/extended'

const labels = {
  ...requestLabels, ...jobLabels, ...grantLabels,
  DISABLED: 'Đã vô hiệu hóa', ARCHIVED: 'Đã xóa · giữ lịch sử', LOCKED: 'Đã khóa',
  PENDING: 'Chờ xử lý', COMPLETED: 'Hoàn tất',
  RECOVERING: 'Đang khôi phục', NOT_ISSUED: 'Chưa có thẻ đang hoạt động',
  RELEASE_FROZEN: 'Đang khóa', RELEASE_OPEN: 'Đang mở',
  DISCONNECTED: 'Chưa kết nối', SERVICE_OFFLINE: 'Mất kết nối', CARD_OWNER_MISMATCH: 'Thẻ không khớp',
  NOT_REVOKED: 'Chưa thu hồi', SYNC_PENDING: 'Chưa xác nhận', SYNCED: 'Đã đồng bộ',
  ISSUED: 'Đã cấp', CARD_ISSUED: 'Đã cấp thẻ', CONSUMED: 'Đã sử dụng', REVOKED: 'Đã thu hồi',
  EXPIRED: 'Hết hạn', INVALIDATED: 'Mất hiệu lực', ACTIVE: 'Đang hoạt động', VALID: 'Còn hạn', EXPIRING: 'Sắp hết hạn',
  CONNECTED: 'Đã kết nối thẻ', PIN_VERIFIED: 'Đã xác thực PIN', IN_READER: 'Đang trong đầu đọc',
  SIGNATURE_VALID: 'Chữ ký hợp lệ', DEPLOYABLE: 'Đủ điều kiện triển khai',
  GRANT_PENDING: 'Khoản cấp chờ nhận', GRANT_ACCEPTED: 'Đã nhận hạn mức',
  RECONCILED: 'Đã đối soát', PENDING_RECONCILIATION: 'Chờ đối soát',
  UNKNOWN: 'Chưa xác định kết quả',
} as const

type Status = keyof typeof labels
const tones = {
  success: { icon: CheckCircle2, classes: 'border-emerald-200 bg-emerald-50 text-emerald-800' },
  info: { icon: Info, classes: 'border-blue-200 bg-blue-50 text-blue-800' },
  warning: { icon: Clock, classes: 'border-amber-200 bg-amber-50 text-amber-900' },
  danger: { icon: AlertCircle, classes: 'border-rose-200 bg-rose-50 text-rose-800' },
  neutral: { icon: Info, classes: 'border-slate-200 bg-slate-100 text-slate-600' },
}
const statusTones: Partial<Record<Status, keyof typeof tones>> = {
  APPROVED: 'success', SUCCEEDED: 'success', ISSUED: 'success', CARD_ISSUED: 'success', ACTIVE: 'success', VALID: 'success',
  PIN_VERIFIED: 'success', SIGNATURE_VALID: 'success', DEPLOYABLE: 'success', GRANT_ACCEPTED: 'success',
  RECONCILED: 'success', ACCEPTED: 'success', COMPLETED: 'success', RELEASE_OPEN: 'success', SYNCED: 'success',
  PENDING_RECONCILIATION: 'info', CLAIMING: 'info', RECOVERING: 'info',
  PENDING_APPROVAL: 'warning', PARTIALLY_APPROVED: 'warning', PREPARED: 'info', STARTED: 'info',
  CONNECTED: 'info', IN_READER: 'info', GRANT_PENDING: 'warning', PENDING_ACCEPTANCE: 'warning',
  PENDING: 'warning', EXPIRING: 'warning', UNKNOWN: 'warning', SYNC_PENDING: 'warning', LOCKED: 'danger', SERVICE_OFFLINE: 'danger', CARD_OWNER_MISMATCH: 'danger',
  REJECTED: 'danger', FAILED: 'danger', REVOKED: 'danger', EXPIRED: 'danger', INVALIDATED: 'danger', RELEASE_FROZEN: 'danger',
}

export function StatusBadge({ status, label }: { status: string; label?: string }) {
  const known = Object.hasOwn(labels, status) ? status as Status : undefined
  const tone = (known && statusTones[known]) || 'neutral'
  const { icon: Icon, classes } = tones[tone]
  return <span data-status={status} data-tone={tone} className={`inline-flex max-w-full items-center gap-1.5 rounded-full border px-2.5 py-1 align-middle text-xs leading-4 font-semibold ${classes}`}>
    <Icon size={14} className="shrink-0" aria-hidden="true" /><span className="min-w-0">{label ?? (known ? labels[known] : status)}</span>
  </span>
}
