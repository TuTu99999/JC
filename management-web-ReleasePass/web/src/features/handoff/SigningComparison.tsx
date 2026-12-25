import { ArrowRight, ChevronRight, Code2, ShieldAlert, ShieldCheck } from 'lucide-react'
import { Link } from 'react-router-dom'
import type { Comparison } from '@/types/extended'
import type { Artifact } from '@/types/phase-two'
import { apkWarning } from './signing-labels'
import { permissionInfo } from '@/lib/android-permissions'
import { ProvenanceLine } from '@/features/ci/BuildProvenance'

/** Only summarize here; the full comparison lives on the request's compare page. */
export function SigningComparison({ comparison, requestId }: { comparison: Comparison; requestId: string }) {
  const { baseline, proposed, permissions_added: added, permissions_removed: removed } = comparison
  const sameCertificate = baseline?.certificate_sha256 === proposed.certificate_sha256
  const sameApk = baseline?.sha256 === proposed.sha256
  const riskyAdded = added.filter((name) => permissionInfo(name).sensitive).length
  return <div className="space-y-5">
    <p className="break-all font-mono text-sm text-muted-foreground">{proposed.package_name}</p>
    <div className="grid grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)] items-center gap-3 sm:gap-6">
      <VersionPreview label="Đang cài" artifact={baseline} />
      <ArrowRight size={24} className="text-muted-foreground" aria-hidden="true" />
      <VersionPreview label="Đề nghị" artifact={proposed} proposed />
    </div>
    <ul className="flex flex-wrap gap-2 text-sm" aria-label="Thay đổi chính">
      <li className="inline-flex items-center gap-2 rounded-lg bg-info-soft px-3 py-2 text-info">
        <Code2 size={16} aria-hidden="true" />
        {!baseline ? 'Phát hành đầu tiên' : sameApk ? 'Nội dung APK không đổi' : 'Nội dung APK thay đổi'}
      </li>
      {baseline && <li className={`inline-flex items-center gap-2 rounded-lg px-3 py-2 ${sameCertificate ? 'bg-success-soft text-success' : 'bg-destructive/10 text-destructive'}`}>
        {sameCertificate ? <ShieldCheck size={16} aria-hidden="true" /> : <ShieldAlert size={16} aria-hidden="true" />}
        {sameCertificate ? 'Cùng chứng chỉ ký' : 'Chứng chỉ ký thay đổi'}
      </li>}
      {baseline && baseline.package_name !== proposed.package_name && <li className="rounded-lg bg-warning-soft px-3 py-2 text-warning">Package thay đổi</li>}
      {added.length > 0 && <li className="rounded-lg bg-warning-soft px-3 py-2 text-warning">Thêm {added.length} quyền Android</li>}
      {riskyAdded > 0 && <li className="inline-flex items-center gap-2 rounded-lg bg-destructive/10 px-3 py-2 text-destructive">
        <ShieldAlert size={16} aria-hidden="true" />{riskyAdded} quyền mới nhạy cảm</li>}
      {removed.length > 0 && <li className="rounded-lg bg-secondary px-3 py-2 text-muted-foreground">Bỏ {removed.length} quyền Android</li>}
    </ul>
    <ProvenanceLine baseline={baseline} proposed={proposed} />
    {comparison.policy_warnings.length > 0 && <ul className="space-y-1 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-950" aria-label="Cảnh báo chính sách APK">
      {comparison.policy_warnings.map((warning) => <li key={warning}>{apkWarning(warning)}</li>)}
    </ul>}
    <Link className="read-link inline-flex min-h-11 items-center gap-2 font-semibold no-underline" to={`/requests/${requestId}/compare`}>
      Xem so sánh chi tiết<ChevronRight size={18} aria-hidden="true" />
    </Link>
  </div>
}

function VersionPreview({ label, artifact, proposed = false }: { label: string; artifact: Artifact | null; proposed?: boolean }) {
  return <section aria-label={label} className={`min-w-0 self-stretch rounded-xl p-4 sm:p-6 ${proposed ? 'bg-primary/10' : 'bg-surface-subtle'}`}>
    <h3 className="mb-3 text-sm font-medium text-muted-foreground">{label}</h3>
    {artifact ? <div className="flex flex-wrap items-baseline gap-x-2 gap-y-1">
      <p className="min-w-0 break-all text-2xl font-semibold tracking-tight sm:text-4xl">{artifact.version_name || `#${artifact.version_code}`}</p>
      {artifact.version_name && <span className="break-all text-xs text-muted-foreground" aria-label={`Mã phiên bản ${artifact.version_code}`}>#{artifact.version_code}</span>}
    </div> : <p className="text-sm text-muted-foreground">Chưa có bản cài</p>}
  </section>
}
