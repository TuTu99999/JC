import type { Artifact } from '@/types/phase-two'

export const apkVersion = (apk: Artifact) =>
  apk.version_name ? `${apk.version_name} · #${apk.version_code}` : `#${apk.version_code}`

const warningLabels: Readonly<Record<string, string>> = {
  APK_POLICY_MISSING: 'Dự án chưa có chính sách APK.',
  PACKAGE_MISMATCH: 'Package APK khác chính sách dự án.',
  CERTIFICATE_MISMATCH: 'Chứng chỉ Android khác chính sách dự án.',
  PERMISSIONS_ADDED: 'APK yêu cầu thêm quyền Android.',
  VERSION_NOT_INCREASED: 'versionCode không cao hơn bản đang chạy trên thiết bị.',
}

export const apkWarning = (warning: string) => warningLabels[warning] ?? warning
