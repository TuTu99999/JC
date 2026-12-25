import type { ComponentProps } from 'react'
import { CopyId } from './CopyId'
import { PersonLabel } from './PersonLabel'
import { StatusBadge } from './StatusBadge'

export function CardSummary({ owner, status, imageName, cardId }: {
  owner?: ComponentProps<typeof PersonLabel>; status: ComponentProps<typeof StatusBadge>['status']
  imageName?: string; cardId: string
}) {
  return <section className="panel space-y-3">
    <h2 className="text-section font-semibold">Thông tin thẻ</h2>
    {owner ? <PersonLabel {...owner} /> : <p>Chưa có chủ thẻ</p>}
    <div><StatusBadge status={status} /></div>
    {imageName && <p className="text-text-secondary">Ảnh giả lập · {imageName}</p>}
    <CopyId label="Card ID" value={cardId} />
  </section>
}
