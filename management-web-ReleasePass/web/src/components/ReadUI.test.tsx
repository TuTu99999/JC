import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { EpochTime, HashText, StatusBadge } from './ReadUI'

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
})

it('labels request, approval, job, and card states with readable text', () => {
  const { rerender } = render(<StatusBadge status="PENDING_APPROVAL" />)
  expect(screen.getByText('Chờ duyệt')).toBeVisible()
  rerender(<StatusBadge status="CONSUMED" />)
  expect(screen.getByText('Đã sử dụng')).toBeVisible()
  rerender(<StatusBadge status="UNKNOWN" />)
  expect(screen.getByText('Chưa xác định kết quả')).toBeVisible()
  rerender(<StatusBadge status="EXPIRING" />)
  expect(screen.getByText('Sắp hết hạn')).toBeVisible()
})

it('renders epoch seconds in Vietnam time with a machine-readable datetime', () => {
  render(<EpochTime seconds={1_767_225_600} />)
  const time = screen.getByText(/07:00:00/)
  expect(time).toHaveAttribute('datetime', '2026-01-01T00:00:00.000Z')
})

it('shows an abbreviated hash and copies the complete value', async () => {
  const hash = 'ab'.repeat(32)
  const writeText = vi.fn().mockResolvedValue(undefined)
  const original = Object.getOwnPropertyDescriptor(navigator, 'clipboard')
  Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText } })
  try {
    render(<HashText hash={hash} label="chứng chỉ" />)
    expect(screen.getByText('abababab…abababab')).toHaveAttribute('title', hash)
    fireEvent.click(screen.getByRole('button', { name: 'Sao chép chứng chỉ' }))
    await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent('Đã sao chép'))
    expect(writeText).toHaveBeenCalledWith(hash)
  } finally {
    if (original) Object.defineProperty(navigator, 'clipboard', original)
    else Reflect.deleteProperty(navigator, 'clipboard')
  }
})
