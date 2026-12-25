import { cleanup, render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, expect, it } from 'vitest'
import { mockArtifacts } from '@/mocks/seed'
import type { Comparison } from '@/types/extended'
import { SigningComparison } from './SigningComparison'

afterEach(cleanup)

const baseline = { ...mockArtifacts[0].artifact, version_name: '1.0', version_code: '1', sha256: 'a'.repeat(64) }
const proposed = { ...baseline, version_name: '2.0', version_code: '9007199254740993', sha256: 'b'.repeat(64) }
const comparison: Comparison = {
  baseline, proposed, base_deployment_id: 'baseline', comparison_version: 'c'.repeat(64),
  permissions_added: [], permissions_removed: [], policy_warnings: [],
}

function show(value = comparison) {
  render(<MemoryRouter><SigningComparison comparison={value} requestId="selected-request" /></MemoryRouter>)
}

it('summarizes the actual versions and preserves large build codes without repeating the full comparison', () => {
  show()
  expect(within(screen.getByRole('region', { name: 'Đang cài' })).getByText('1.0')).toBeVisible()
  expect(within(screen.getByRole('region', { name: 'Đề nghị' })).getByText('2.0')).toBeVisible()
  expect(screen.getByLabelText('Mã phiên bản 9007199254740993')).toHaveTextContent('#9007199254740993')
  expect(screen.getByText('Nội dung APK thay đổi')).toBeVisible()
  expect(screen.getByText('Cùng chứng chỉ ký')).toBeVisible()
  expect(screen.getByRole('link', { name: 'Xem so sánh chi tiết' })).toHaveAttribute('href', '/requests/selected-request/compare')
  expect(screen.queryByRole('table')).not.toBeInTheDocument()
  expect(screen.queryByText(baseline.sha256)).not.toBeInTheDocument()
  expect(screen.queryByText(comparison.comparison_version)).not.toBeInTheDocument()
  expect(screen.queryByText(/0 quyền Android/)).not.toBeInTheDocument()
})

it('shows changed certificate, package, permission counts and backend policy warnings', () => {
  show({ ...comparison, proposed: { ...proposed, package_name: 'com.changed.apk', certificate_sha256: 'd'.repeat(64) },
    permissions_added: ['android.permission.CAMERA', 'android.permission.RECORD_AUDIO'],
    permissions_removed: ['android.permission.READ_CONTACTS'], policy_warnings: ['CERTIFICATE_MISMATCH'] })
  expect(screen.getByText('Chứng chỉ ký thay đổi')).toBeVisible()
  expect(screen.queryByText('Cùng chứng chỉ ký')).not.toBeInTheDocument()
  expect(screen.getByText('Package thay đổi')).toBeVisible()
  expect(screen.getByText('Thêm 2 quyền Android')).toBeVisible()
  expect(screen.getByText('Bỏ 1 quyền Android')).toBeVisible()
  expect(screen.getByRole('list', { name: 'Cảnh báo chính sách APK' })).toHaveTextContent('Chứng chỉ Android khác chính sách dự án.')
})

it('handles first release without claiming a match with a nonexistent installed APK', () => {
  show({ ...comparison, baseline: null, base_deployment_id: null })
  expect(screen.getByText('Chưa có bản cài')).toBeVisible()
  expect(screen.getByText('Phát hành đầu tiên')).toBeVisible()
  expect(screen.queryByText('Cùng chứng chỉ ký')).not.toBeInTheDocument()
  expect(screen.queryByText('Nội dung APK thay đổi')).not.toBeInTheDocument()
})

it('does not report a changed APK when the backend reports identical files', () => {
  show({ ...comparison, proposed: baseline })
  expect(screen.getByText('Nội dung APK không đổi')).toBeVisible()
  expect(screen.queryByText('Nội dung APK thay đổi')).not.toBeInTheDocument()
})
