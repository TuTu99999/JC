import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, it, vi } from 'vitest'
import { ApiError } from '@/api/client'
import { adminApi } from '@/api/endpoints/admin'
import { AdminForm, KeyedAdminForm } from './AdminForm'
import { AssignMembership } from './MembershipForm'

vi.mock('@/auth/session-context', () => ({ useSession: () => ({ maintenance: null }) }))

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
})

it('keeps the username, clears the password and focuses the rejected field', async () => {
  const user = userEvent.setup()
  const save = vi.fn().mockRejectedValue(new ApiError(422, 'VALIDATION_ERROR', 'Tài khoản không hợp lệ.',
    [{ field: 'username', message: 'Tên đăng nhập đã được dùng.' }], 'trace-admin'))
  render(<AdminForm title="Tạo tài khoản" submitLabel="Lưu"
    fields={[{ name: 'username', label: 'Tên đăng nhập' }, { name: 'password', label: 'Mật khẩu', type: 'password' }]}
    action={save} />)
  await user.type(screen.getByLabelText('Tên đăng nhập'), 'demo')
  await user.type(screen.getByLabelText('Mật khẩu'), 'example-password')
  await user.click(screen.getByRole('button', { name: 'Lưu' }))
  expect(await screen.findByText('Tên đăng nhập đã được dùng.')).toBeVisible()
  expect(screen.getByLabelText('Tên đăng nhập')).toHaveFocus()
  expect(screen.getByLabelText('Tên đăng nhập')).toHaveValue('demo')
  expect(screen.getByLabelText('Mật khẩu')).toHaveValue('')
  expect(screen.getByText('trace-admin')).toBeInTheDocument()
})

it('shows the target project before sending the membership change', async () => {
  const user = userEvent.setup()
  const assign = vi.spyOn(adminApi, 'assign').mockResolvedValue({ id: 'account', username: 'lan', display_name: null, roles: ['APPROVER'] })
  const saved = vi.fn()
  render(<AssignMembership project={{ value: 'p2', label: 'P2' }} users={[{ value: 'account', label: 'lan' }]} onSaved={saved} />)
  await user.selectOptions(screen.getByLabelText('Tài khoản'), 'account')
  await user.selectOptions(screen.getByLabelText('Vai trò'), 'APPROVER')
  await user.click(screen.getByRole('button', { name: 'Gán vai trò' }))
  expect(screen.getByText('Gán Approver cho lan tại P2?')).toBeVisible()
  expect(assign).not.toHaveBeenCalled()
  await user.click(screen.getByRole('button', { name: 'Xác nhận' }))
  expect(await screen.findByText('Đã lưu thành công.')).toBeVisible()
  expect(assign).toHaveBeenCalledWith('p2', 'account', 'APPROVER')
  expect(saved).toHaveBeenCalledWith('p2', 'account', 'APPROVER')
})

it('retries creating an environment with the original key and body', async () => {
  const user = userEvent.setup()
  const save = vi.fn().mockRejectedValueOnce(new ApiError(0, 'BACKEND_UNAVAILABLE', 'Offline')).mockResolvedValueOnce({})
  render(<KeyedAdminForm title="Tạo môi trường" submitLabel="Tạo"
    fields={[{ name: 'name', label: 'Tên môi trường' }]} successMessage="Đã tạo môi trường."
    action={save} onSaved={vi.fn()} />)
  await user.type(screen.getByLabelText('Tên môi trường'), 'staging')
  await user.click(screen.getByRole('button', { name: 'Tạo' }))
  expect(await screen.findByRole('button', { name: 'Thử lại' })).toBeVisible()
  expect(screen.getByRole('button', { name: 'Tạo' })).toBeDisabled()
  await user.click(screen.getByRole('button', { name: 'Thử lại' }))
  expect(await screen.findByText('Đã tạo môi trường.')).toBeVisible()
  expect(save).toHaveBeenCalledTimes(2)
  expect(save.mock.calls[1]).toEqual(save.mock.calls[0])
  expect(save.mock.calls[0][0].body).toBe('{"name":"staging"}')
})
