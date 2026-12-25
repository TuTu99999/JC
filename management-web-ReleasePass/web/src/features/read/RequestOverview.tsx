import type { ReactNode } from 'react'
import { Package, Smartphone, Users } from 'lucide-react'
import { CopyField, EpochTime, HashText, QueryView, StatusBadge } from '@/components/ReadUI'
import { formatBytes } from '@/lib/format'
import type { Device, ReleaseRequest } from '@/types/phase-one'
import type { Artifact } from '@/types/phase-two'
import { actionLabels } from './request-labels'

type Target = { data?: { environment?: string; device?: Device }; error: Error | null }

/** Top card: what the request is, its state and what the viewer can do with it. */
export function RequestHero({ request, artifact, children }: {
  request: ReleaseRequest; artifact?: Artifact; children?: ReactNode
}) {
  return <section aria-label="Tóm tắt yêu cầu" className="overflow-hidden rounded-panel border border-border bg-surface">
    <div className="flex flex-wrap items-start justify-between gap-4 p-5 sm:p-6">
      <div className="min-w-0 space-y-2">
        <div className="flex flex-wrap items-center gap-2">
          <StatusBadge status={request.status} />
          <span className="rounded-full border border-border bg-surface-subtle px-3 py-0.5 text-xs font-semibold text-text-secondary">
            {actionLabels[request.action]}</span>
        </div>
        <p className="whitespace-pre-wrap break-words text-xl font-semibold">{request.reason || '—'}</p>
        <p className="break-all text-sm text-text-secondary">
          {artifact ? `${artifact.package_name} · ${artifact.version_name || artifact.version_code} · ` : ''}
          Cập nhật <EpochTime seconds={request.updated_at} />
        </p>
      </div>
      <div className="flex min-w-0 items-center gap-1 rounded-control bg-surface-subtle px-3 py-1.5 text-sm">
        <span className="text-text-secondary">Mã yêu cầu</span>
        <code title={request.id} className="text-xs">{request.id.slice(0, 8)}…{request.id.slice(-8)}</code>
        <CopyField value={request.id} label="mã yêu cầu" />
      </div>
    </div>
    {children && <footer role="group" aria-label="Thao tác yêu cầu phát hành"
      className="flex min-w-0 flex-wrap items-start justify-end gap-3 border-t border-border bg-surface-subtle/60 px-5 py-4 sm:px-6">{children}</footer>}
  </section>
}

export function RequestOverview({ request, target, artifact, memberName }: {
  request: ReleaseRequest
  target: Target
  artifact?: Artifact
  memberName: (id: string | null) => string
}) {
  return <section aria-labelledby="request-information-heading">
    <h2 id="request-information-heading" className="sr-only">Thông tin yêu cầu</h2>
    <div className="grid gap-4 lg:grid-cols-3">
      <Block icon={<Package size={20} aria-hidden="true" />} title="Bản phát hành">
        {artifact ? <>
          <Information label="Package"><span className="break-all">{artifact.package_name}</span></Information>
          <Information label="Phiên bản">{artifact.version_name || '—'} <span className="font-mono text-text-secondary">({artifact.version_code})</span></Information>
          <Information label="Dung lượng">{formatBytes(artifact.size)}</Information>
          <Information label="SHA-256"><HashText hash={artifact.sha256} label="SHA-256 APK" /></Information>
        </> : <p className="text-sm text-text-secondary">Đang tải thông tin APK…</p>}
      </Block>
      <Block icon={<Smartphone size={20} aria-hidden="true" />} title="Đích triển khai">
        <QueryView query={target}>{({ environment, device }) => <>
          <Information label="Môi trường">{environment ?? 'Không tìm thấy môi trường'}</Information>
          <Information label="Thiết bị">{device?.name ?? 'Không tìm thấy thiết bị'}</Information>
          {device?.serial && <Information label="Serial"><span className="break-all font-mono text-xs">{device.serial}</span></Information>}
        </>}</QueryView>
      </Block>
      <Block icon={<Users size={20} aria-hidden="true" />} title="Người tham gia">
        <Information label="Người tạo">{memberName(request.requester_id)}</Information>
        <Information label="Người duyệt">{request.approver_ids?.map(memberName).join(', ') || memberName(request.approver_id)}</Information>
        <Information label="Developer">{request.developer_confirmation
          ? <><span className="text-emerald-700">Đã ký xác nhận</span> · <EpochTime seconds={request.developer_confirmation.confirmed_at} /></>
          : <span className="text-text-secondary">Chưa ký xác nhận</span>}</Information>
        <Information label="Tạo lúc"><EpochTime seconds={request.created_at} /></Information>
      </Block>
    </div>
  </section>
}

function Block({ icon, title, children }: { icon: ReactNode; title: string; children: ReactNode }) {
  return <section aria-label={title} className="min-w-0 rounded-panel border border-border bg-surface p-5">
    <h3 className="section-title mb-4"><span className="rounded-control bg-primary-soft p-2 text-primary-hover">{icon}</span>{title}</h3>
    <dl className="space-y-3 text-sm">{children}</dl>
  </section>
}

function Information({ label, children }: { label: string; children: ReactNode }) {
  return <div className="grid min-w-0 grid-cols-[6.5rem_minmax(0,1fr)] items-baseline gap-3">
    <dt className="text-text-secondary">{label}</dt>
    <dd className="min-w-0 break-words font-medium">{children}</dd>
  </div>
}
