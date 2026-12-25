import { CopyField, HashText, StatusBadge } from '@/components/ReadUI'
import type { Transaction } from '@/types/extended'
const quantity = (value: string) => new Intl.NumberFormat('vi-VN').format(BigInt(value))

export function QuotaEvidence({ item }: { item: Transaction }) {
  const fields = [
    ['Giao dịch', item.transaction_id], ['Chủ thẻ', item.owner_id], ['Card ID', item.card_id],
    ['Admin cấp', item.granted_by], ['Project', item.project_id], ['Yêu cầu', item.request_id],
    ['Revision', item.revision], ['Quyết định', item.decision], ['Mã khoản cấp', item.grant_id],
    ['Operation ID', item.operation_id], ['Số dư trước', quantity(item.balance_before)],
    ['Phiên bản khóa', item.key_version], ['Counter ký', item.sign_counter],
  ]
  return <details><summary className="min-h-11 cursor-pointer py-3">Xem bằng chứng</summary>
    <dl className="min-w-56 space-y-1">
      {fields.map(([label, value]) => <div key={label}><dt className="text-muted-foreground">{label}</dt><dd className="break-all">{value ?? '—'}</dd></div>)}
      <div><dt className="text-muted-foreground">Đối soát</dt><dd><StatusBadge status={item.status} label={item.status === 'RECONCILED' ? 'Đã đối soát' : 'Đã dùng trên thẻ, chờ đối soát'} /></dd></div>
      <div><dt>SHA-256 descriptor</dt><dd><HashText hash={item.descriptor_hash} label="descriptor hash" /></dd></div>
      <div><dt>Chữ ký ECC</dt><dd><code className="break-all">{item.signature_hex}</code><CopyField value={item.signature_hex} label="chữ ký ECC" /></dd></div>
    </dl>
  </details>
}
