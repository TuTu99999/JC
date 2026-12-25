import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { apiRequest } from '@/api/client'
import { PasswordForm } from './ChangePasswordPage'

vi.mock('@/api/client', async (importOriginal) => ({
  ...await importOriginal<typeof import('@/api/client')>(),
  apiRequest: vi.fn(),
}))

afterEach(() => {
  cleanup()
  vi.resetAllMocks()
})

it('checks confirmation before submitting only the two API fields', async () => {
  vi.mocked(apiRequest).mockResolvedValue(new Response(null, { status: 204 }))
  render(<PasswordForm readOnly={false} />)
  const current = screen.getByLabelText('Mật khẩu hiện tại', { exact: true })
  const next = screen.getByLabelText('Mật khẩu mới', { exact: true })
  const confirm = screen.getByLabelText('Xác nhận mật khẩu mới', { exact: true })
  const save = screen.getByRole('button', { name: 'Lưu mật khẩu' })

  expect(current).toHaveAttribute('type', 'password')
  const eye = screen.getByRole('button', { name: 'Hiện mật khẩu hiện tại' })
  expect(eye).toHaveTextContent('')
  expect(eye.querySelector('svg')).not.toBeNull()
  fireEvent.click(eye)
  expect(current).toHaveAttribute('type', 'text')
  expect(screen.getByRole('button', { name: 'Ẩn mật khẩu hiện tại' })).toHaveAttribute('aria-pressed', 'true')
  fireEvent.blur(eye)
  expect(current).toHaveAttribute('type', 'password')
  fireEvent.change(current, { target: { value: 'releasepass-demo' } })
  fireEvent.change(next, { target: { value: 'releasepass-updated' } })
  fireEvent.change(confirm, { target: { value: 'releasepass-mismatch' } })
  fireEvent.click(save)
  expect(confirm).toHaveAccessibleDescription('Mật khẩu xác nhận không khớp.')
  expect(apiRequest).not.toHaveBeenCalled()

  fireEvent.change(confirm, { target: { value: 'releasepass-updated' } })
  fireEvent.click(save)
  expect(await screen.findByText(/Các phiên khác đã bị đăng xuất/)).toBeVisible()
  expect(apiRequest).toHaveBeenCalledWith('/auth/change-password', expect.objectContaining({
    method: 'POST',
    body: JSON.stringify({ current_password: 'releasepass-demo', new_password: 'releasepass-updated' }),
  }))
  expect(current).toHaveValue('')
})
