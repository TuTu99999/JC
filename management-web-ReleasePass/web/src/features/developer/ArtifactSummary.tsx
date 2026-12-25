import { CopyId } from '@/components/ui/CopyId'
import { EpochTime } from '@/components/ReadUI'
import { formatBytes } from '@/lib/format'
import type { Artifact } from '@/types/phase-two'
import { PermissionTag } from '@/components/ui/PermissionTag'
import { sortPermissions } from '@/lib/android-permissions'
import { ProvenanceDetails } from '@/features/ci/BuildProvenance'


// Shared by the upload result and the APK detail dialog.
export function ArtifactSummary({ item, uploader }: { item: Artifact; uploader?: string }) {
  const sdk = [item.min_sdk && `min ${item.min_sdk}`, item.target_sdk && `target ${item.target_sdk}`].filter(Boolean).join(' · ')
  return <div className="space-y-4">
    <dl className="grid gap-x-6 gap-y-3 rounded-control border border-border p-4 text-sm sm:grid-cols-2">
      <div className="sm:col-span-2"><dt className="text-text-secondary">Package</dt><dd className="break-all font-semibold">{item.package_name}</dd></div>
      <div><dt className="text-text-secondary">Phiên bản</dt><dd className="font-medium">{item.version_name || '—'} <span className="font-mono text-text-secondary">({item.version_code})</span></dd></div>
      <div><dt className="text-text-secondary">Dung lượng</dt><dd className="font-medium">{formatBytes(item.size)}</dd></div>
      <div><dt className="text-text-secondary">Android SDK</dt><dd className="font-medium">{sdk || '—'}</dd></div>
      <div><dt className="text-text-secondary">Tải lên</dt><dd className="font-medium">{uploader ? uploader + ' · ' : ''}<EpochTime seconds={item.created_at} /></dd></div>
    </dl>
    <ProvenanceDetails artifact={item} />
    <section aria-label="Quyền Android" className="space-y-2">
      <h3 className="text-sm font-semibold">Quyền Android · {item.permissions.length}</h3>
      {item.permissions.length === 0 ? <p className="text-sm text-text-secondary">APK không khai báo quyền nào.</p> :
        <ul className="flex max-h-40 flex-wrap gap-2 overflow-y-auto">
          {sortPermissions(item.permissions).map((permission) => <li key={permission.name} className="max-w-full"><PermissionTag item={permission} /></li>)}
        </ul>}
    </section>
    <section aria-label="Định danh APK" className="space-y-2 text-sm">
      <div><p className="text-text-secondary">SHA-256 APK</p><CopyId value={item.sha256} label="SHA-256 APK" /></div>
      <div><p className="text-text-secondary">SHA-256 chứng chỉ ký</p><CopyId value={item.certificate_sha256} label="SHA-256 chứng chỉ" /></div>
    </section>
  </div>
}
