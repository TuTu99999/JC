import { ProvenanceCompare } from '@/features/ci/BuildProvenance'
import { ValidatedForm } from '@/components/ValidatedForm'
import { PaginatedItems } from '@/components/ui/Pagination'
import { useQueries, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type ReactNode } from 'react'
import { RefreshCw } from 'lucide-react'
import { ApiError } from '@/api/client'
import { adminApi } from '@/api/endpoints/admin'
import { canManageCards } from '@/auth/permissions'
import type { Me } from '@/types/phase-one'
import { extendedApi } from '@/api/endpoints/phase-six'
import { createMutationIntent } from '@/api/idempotency'
import { useSession } from '@/auth/session-context'
import { CopyField, EmptyState, EpochTime, HashText, QueryView } from '@/components/ReadUI'
import { features, verificationLab } from '@/config/features'
import { MutationFeedback } from '@/features/developer/MutationFeedback'
import { useIdempotentMutation } from '@/features/developer/useIdempotentMutation'
import { apkFileError } from '@/features/developer/validation'
import { formatBytes } from '@/lib/format'
import { verificationLabels, type Verification } from '@/types/extended'
import type { Artifact } from '@/types/phase-two'
import { Unavailable } from './Unavailable'
import { PermissionTag } from '@/components/ui/PermissionTag'
import { sortPermissions } from '@/lib/android-permissions'
import { apkWarning } from '@/features/handoff/signing-labels'

const verificationReasons: Record<string, string> = {
  'No valid signature evidence.': 'Chưa có chữ ký hợp lệ cho yêu cầu này.',
  'Signed content no longer matches request.': 'Nội dung đã ký không khớp yêu cầu hiện tại.',
  'APK bytes do not match the recorded SHA-256.': 'Tệp APK không khớp mã SHA-256 đã ghi nhận.',
  'Required distinct approvals are missing.': 'Chưa đủ chữ ký của những người duyệt được chỉ định.',
  'Card, key, PIN or approver is unavailable.': 'Thẻ, khóa ký, PIN hoặc quyền người duyệt không còn hiệu lực.',
  'Approval is unavailable or already used.': 'Lượt duyệt không còn hiệu lực hoặc đã được sử dụng.',
  'Project release activity is frozen.': 'Dự án đang bị khóa phát hành.',
}

function EvidenceLayout({ title, action, children }: {
  title: string; action: ReactNode; children: ReactNode
}) {
  return <section className="min-w-0 space-y-5" aria-label={title}>
    <header className="flex flex-wrap items-center justify-between gap-3">
      <h2 className="section-title">{title}</h2>
      {action}
    </header>
    <div className="min-w-0 space-y-5">{children}</div>
  </section>
}

export function ComparisonPage({ requestId }: { requestId: string }) {
  return features.apkCompare ? <ComparisonContent requestId={requestId} /> : <Unavailable title="So sánh APK" />
}

function ComparisonContent({ requestId }: { requestId: string }) {
  const query = useQuery({ queryKey: ['comparison', requestId], queryFn: ({ signal }) => extendedApi.comparison(requestId, signal) })
  return <EvidenceLayout title="So sánh APK" action={
    <button type="button" className="read-button inline-flex items-center gap-2" disabled={query.isFetching} onClick={() => void query.refetch()}>
      <RefreshCw aria-hidden="true" size={16} className={query.isFetching ? 'motion-safe:animate-spin' : ''} />Tải lại so sánh
    </button>}>
    {query.error instanceof ApiError && query.error.code === 'COMPARISON_STALE' && <p role="status">Bản so sánh đã cũ. Tải lại để xem phiên bản hiện tại.</p>}
    <QueryView query={query}>{(item) => <>
      <div className="grid items-stretch gap-4 min-[900px]:grid-cols-2">
        <ArtifactSnapshot title="Bản đang cài" item={item.baseline} />
        <ArtifactSnapshot title="Bản đề nghị" item={item.proposed} />
      </div>
      <ProvenanceCompare baseline={item.baseline} proposed={item.proposed} />
      <section className="panel space-y-4">
        <div>
          <h2 className="section-title">Quyền Android khai báo</h2>
          <p className="mt-1 text-sm text-text-secondary">{item.baseline
            ? 'So với bản đang cài trên thiết bị. Quyền nhạy cảm được tô đỏ và xếp lên đầu.'
            : 'Thiết bị chưa có bản nền, nên mọi quyền của bản đề nghị đều tính là quyền thêm.'}</p>
        </div>
        {item.policy_warnings.length > 0 && <ul aria-label="Cảnh báo chính sách APK" className="space-y-1 rounded-control border border-amber-200 bg-amber-50 p-4 text-sm text-amber-950">
          {item.policy_warnings.map((warning) => <li key={warning}>{apkWarning(warning)}</li>)}
        </ul>}
        <div className="grid gap-4 sm:grid-cols-2">
          <PermissionList title="Quyền thêm" empty="Không có quyền mới." values={item.permissions_added} />
          <PermissionList title="Quyền bỏ" empty="Không bỏ quyền nào." values={item.permissions_removed} />
        </div>
        <div className="text-sm">Phiên bản so sánh <HashText hash={item.comparison_version} label="phiên bản so sánh" /></div>
      </section>
    </>}</QueryView>
  </EvidenceLayout>
}

function ArtifactSnapshot({ title, item }: { title: string; item: Artifact | null }) {
  return <section className="panel min-w-0 space-y-5" aria-label={title}>
    <h3 className="section-title border-b border-border pb-4">{title}</h3>
    {item ? <dl className="grid grid-cols-2 gap-x-4 gap-y-4 text-sm [&_dt]:text-xs [&_dt]:text-muted-foreground [&_dd]:mt-1">
      <div className="col-span-2"><dt>Package</dt><dd className="break-all font-semibold">{item.package_name}</dd></div>
      <div><dt>Phiên bản</dt><dd className="font-medium">{item.version_name} · <code>{item.version_code}</code></dd></div>
      <div><dt>Dung lượng</dt><dd>{formatBytes(item.size)}</dd></div>
      <div className="col-span-2 border-t border-border pt-4"><dt>Artifact ID</dt><dd className="break-all"><code>{item.id}</code><CopyField value={item.id} label="Artifact ID" /></dd></div>
      <div className="col-span-2"><dt>SHA-256 APK</dt><dd><HashText hash={item.sha256} label="SHA-256 APK" /></dd></div>
      <div className="col-span-2"><dt>SHA-256 chứng chỉ</dt><dd><HashText hash={item.certificate_sha256} label="SHA-256 chứng chỉ" /></dd></div>
    </dl> : <EmptyState>Chưa có bản nền.</EmptyState>}
  </section>
}

function PermissionList({ title, empty, values }: { title: string; empty: string; values: string[] }) {
  const items = sortPermissions(values)
  const risky = items.filter((item) => item.sensitive).length
  return <section aria-label={title} className="min-w-0 rounded-control border border-border p-4">
    <h3 className="flex flex-wrap items-center gap-2 font-semibold">{title}
      <span className="rounded-full bg-surface-subtle px-2 text-xs font-bold text-text-secondary">{values.length}</span>
      {risky > 0 && <span className="rounded-full bg-danger/10 px-2 text-xs font-bold text-danger">{risky} nhạy cảm</span>}</h3>
    {items.length ? <PaginatedItems label={title} as="ul" className="mt-3 flex flex-wrap gap-2">{items.map((item) =>
      <li key={item.name} className="max-w-full"><PermissionTag item={item} /></li>)}</PaginatedItems>
      : <p className="mt-3 text-sm text-text-secondary">{empty}</p>}
  </section>
}

type VerificationProps = { requestId: string; artifact?: Artifact; user?: Me; awaitingApproval?: boolean }

export function VerificationPage({ requestId, ...context }: VerificationProps) {
  return features.verification ? <VerificationContent key={requestId} requestId={requestId} {...context} /> : <Unavailable title="Kiểm chứng" />
}

function VerificationContent({ requestId, artifact, user, awaitingApproval }: VerificationProps) {
  const query = useQuery({ queryKey: ['verification', requestId], queryFn: ({ signal }) => extendedApi.verification(requestId, signal) })
  const [sample, setSample] = useState<Verification>()
  const client = useQueryClient()
  return <EvidenceLayout title="Kiểm chứng" action={
    <button type="button" className="read-button inline-flex items-center gap-2" disabled={query.isFetching} onClick={() => {
      setSample(undefined)
      void client.invalidateQueries({ queryKey: ['verification', requestId] })
    }}><RefreshCw aria-hidden="true" size={16} className={query.isFetching ? 'motion-safe:animate-spin' : ''} />Tải lại kiểm chứng</button>}>
    <QueryView query={query}>{(result) => <VerificationResult result={sample ?? result} artifact={artifact} user={user} awaitingApproval={!sample && awaitingApproval} title={sample ? 'Kết quả trên bản sao thử' : 'Kết quả kiểm chứng'} />}</QueryView>
    {verificationLab && <VerificationTest requestId={requestId} onResult={setSample} />}
  </EvidenceLayout>
}

export function VerificationResult({ result, title, artifact, user, awaitingApproval = false }: {
  result: Verification; title: string; artifact?: Artifact; user?: Me; awaitingApproval?: boolean
}) {
  const evidence = result.evidence ?? []
  const cardIds = [...new Set(evidence.filter(({ descriptor }) => user &&
    (canManageCards(user) || descriptor.approver_user_id === user.id)).map(({ descriptor }) => descriptor.card_id))]
  const keys = useQueries({ queries: cardIds.map((id) => ({
    queryKey: ['admin-card-keys', id], queryFn: ({ signal }: { signal: AbortSignal }) => adminApi.keys(id, signal),
  })) })
  const signature = result.signature_valid.ok
  const eligible = result.can_deploy
  const waiting = awaitingApproval && evidence.length === 0 && !signature && !eligible
  return <section className="panel space-y-4" aria-label={title}>
    <h2 className="section-title">{title}</h2>
    <div className="flex flex-wrap gap-2">
      <span className={signature ? 'rounded-control bg-success-soft px-3 py-1 text-success' : waiting ? 'rounded-control bg-warning-soft px-3 py-1 text-warning' : 'rounded-control bg-danger-soft px-3 py-1 text-danger'}>
        {signature ? 'Chữ ký hợp lệ' : waiting ? 'Chờ ký duyệt' : 'Chữ ký chưa được xác thực'}
      </span>
      <span className={eligible ? 'rounded-control bg-success-soft px-3 py-1 text-success' : 'rounded-control bg-warning-soft px-3 py-1 text-warning'}>
        {eligible ? 'Đủ điều kiện triển khai' : waiting ? 'Chưa thể triển khai' : 'Chưa đủ điều kiện triển khai'}
      </span>
    </div>
    <dl className="grid gap-3 sm:grid-cols-2">
      <div><dt className="font-semibold">SHA-256 APK</dt><dd><HashText hash={artifact?.sha256 ?? evidence[0]?.artifact_sha256} label="SHA-256 APK" /></dd>
        </div>
      <div><dt className="font-semibold">Chứng chỉ Android</dt><dd><HashText hash={artifact?.certificate_sha256 ?? evidence[0]?.descriptor.certificate_sha256} label="SHA-256 chứng chỉ Android" /></dd>
        </div>
    </dl>
    <p className="text-sm text-muted-foreground">Kiểm tra lúc <EpochTime seconds={result.checked_at} /></p>
    <ul className="grid gap-3 lg:grid-cols-2">
      {(Object.keys(verificationLabels) as (keyof typeof verificationLabels)[]).map((key) => {
        const pending = waiting && key !== 'artifact_hash_valid' && key !== 'project_frozen'
        return <li key={key} className="min-w-0 space-y-2 rounded-control border border-border p-4">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <span className="font-medium">{verificationLabels[key]}</span>
          <strong className={`shrink-0 rounded-md px-2 py-1 text-xs ${result[key].ok ? 'bg-success-soft text-success' : pending ? 'bg-warning-soft text-warning' : 'bg-danger-soft text-danger'}`}>{result[key].ok ? 'Đạt' : pending ? 'Chờ ký duyệt' : 'Không đạt'}</strong>
        </div>
        {result[key].reason && !pending && <p className="break-words text-sm text-muted-foreground">{verificationReasons[result[key].reason] ?? result[key].reason}</p>}
      </li>})}
    </ul>
    {evidence.map((entry, index) => {
      const query = keys[cardIds.indexOf(entry.descriptor.card_id)]
      const key = query?.data?.find((item) => item.key_version === entry.key_version && item.fingerprint === entry.fingerprint)
      return <section key={entry.descriptor_hash + index} className="space-y-3 rounded-lg border border-border p-3">
        <h3 className="font-semibold">Lượt ký {index + 1}</h3>
        <div>
          <h4 className="font-semibold">Public key thẻ</h4>
          <p className="text-sm">Phiên bản khóa {entry.key_version} · Dấu vân tay <HashText hash={entry.fingerprint} label="dấu vân tay khóa thẻ" /></p>
          {key ? <p className="break-all text-sm"><code>{key.public_key_hex}</code><CopyField value={key.public_key_hex} label="public key thẻ" /></p>
            : <p className="text-sm text-muted-foreground">{query?.isPending ? 'Đang tải khóa công khai…' : 'Chỉ có dấu vân tay khóa trong bằng chứng được phép xem.'}</p>}
        </div>
        <div>
          <h4 className="font-semibold">Chữ ký phê duyệt</h4>
          <p className="text-sm">Counter <code>{entry.sign_counter}</code> · SHA-256 descriptor <HashText hash={entry.descriptor_hash} label="SHA-256 descriptor" /></p>
          <p className="break-all text-sm"><code>{entry.signature_hex}</code><CopyField value={entry.signature_hex} label="chữ ký phê duyệt" /></p>
        </div>
      </section>
    })}
  </section>
}

function VerificationTest({ requestId, onResult }: { requestId: string; onResult: (result: Verification) => void }) {
  const { maintenance } = useSession()
  const [file, setFile] = useState<File>()
  const [error, setError] = useState('')
  const mutation = useIdempotentMutation(onResult)
  return <ValidatedForm error={mutation.error} className="panel space-y-3" onSubmit={(event) => {
    event.preventDefault()
    const message = apkFileError(file)
    setError(message)
    if (!message && file && !maintenance) mutation.run(createMutationIntent(file, 'application/octet-stream'),
      (intent) => extendedApi.testVerification(requestId, intent))
  }}>
    <h2 className="section-title">Kiểm chứng bản sao trong mock</h2>
    <label className="block space-y-1 text-sm font-medium"><span>Bản sao APK</span>
      <input className="read-select py-2" type="file" accept=".apk" onChange={(event) => setFile(event.target.files?.[0])} /></label>
    {error && <p role="alert" className="text-destructive">{error}</p>}
    <button type="submit" className="read-button" disabled={mutation.pending || !!maintenance}>Kiểm chứng bản sao</button>
    <MutationFeedback {...mutation} disabled={!!maintenance} />
  </ValidatedForm>
}
