import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, expect, it } from 'vitest'
import type { Verification } from '@/types/extended'
import { VerificationResult } from './EvidencePages'

afterEach(cleanup)

it('shows a valid signature even when approval eligibility fails', () => {
  const passed = { ok: true, reason: null }
  const result: Verification = {
    checked_at: 1, can_deploy: false, evidence: [],
    signature_valid: passed, descriptor_matches_request: passed, artifact_hash_valid: passed,
    quorum_met: passed, card_key_pin_valid: passed, project_frozen: passed,
    approval_status: { ok: false, reason: 'Lượt duyệt đã được sử dụng.' },
  }
  const client = new QueryClient()
  render(<QueryClientProvider client={client}>
    <VerificationResult result={result} title="Kiểm chứng" />
  </QueryClientProvider>)

  expect(screen.getByText('Chữ ký hợp lệ', { exact: true })).toBeVisible()
  expect(screen.getByText('Chưa đủ điều kiện triển khai', { exact: true })).toBeVisible()
  expect(screen.getByText('Lượt duyệt đã được sử dụng.')).toBeVisible()
  expect(screen.queryByText('Chi tiết kỹ thuật')).not.toBeInTheDocument()
})

it('shows pending signature checks without masking an APK hash failure', () => {
  const passed = { ok: true, reason: null }
  const pending = { ok: false, reason: 'No valid signature evidence.' }
  const result: Verification = {
    checked_at: 1, can_deploy: false, evidence: [], signature_valid: pending,
    descriptor_matches_request: pending, quorum_met: pending, card_key_pin_valid: pending,
    approval_status: pending, project_frozen: passed,
    artifact_hash_valid: { ok: false, reason: 'APK bytes do not match the recorded SHA-256.' },
  }
  render(<QueryClientProvider client={new QueryClient()}>
    <VerificationResult result={result} title="Kiểm chứng" awaitingApproval />
  </QueryClientProvider>)
  expect(screen.getAllByText('Chờ ký duyệt')).toHaveLength(6)
  expect(screen.getByText('Chưa thể triển khai')).toBeVisible()
  expect(screen.getAllByText('Không đạt')).toHaveLength(1)
  expect(screen.getByText('Tệp APK không khớp mã SHA-256 đã ghi nhận.')).toBeVisible()
  expect(screen.queryByText('No valid signature evidence.')).not.toBeInTheDocument()
})
