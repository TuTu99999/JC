export function ArtifactLabel({ name, packageName, versionName, versionCode }: {
  name?: string; packageName: string; versionName?: string; versionCode?: string
}) {
  return <span className="block min-w-0">
    <strong className="block">{name || packageName || 'Chưa có thông tin APK'}</strong>
    {name && packageName && <span className="block break-all text-xs text-text-secondary">{packageName}</span>}
    {(versionName || versionCode) && <span className="block text-xs text-text-secondary">
      {versionName && `Phiên bản ${versionName}`}{versionName && versionCode && ' · '}{versionCode && `Mã phiên bản ${versionCode}`}
    </span>}
  </span>
}
