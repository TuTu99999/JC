import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { ControlPage } from './ControlPage'
import { ComparisonPage, VerificationPage } from './EvidencePages'

vi.mock('@/config/features', () => ({
  isMockMode: false,
  verificationLab: false,
  features: { apkCompare: false,
    verification: false, dualApproval: false, releaseFreeze: false },
}))

afterEach(() => { cleanup(); vi.unstubAllGlobals() })

it('does not fetch extended data when the feature flags are off', () => {
  const fetch = vi.fn()
  vi.stubGlobal('fetch', fetch)
  render(<>
    <ComparisonPage requestId="request" /><VerificationPage requestId="request" /><ControlPage projectId="project" />
  </>)
  expect(screen.getAllByText('Chức năng cần backend hỗ trợ.')).toHaveLength(3)
  expect(fetch).not.toHaveBeenCalled()
})
