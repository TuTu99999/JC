import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { adminApi } from '@/api/endpoints/admin'
import { ApiError } from '@/api/client'
import type { User } from '@/types/admin'
import { CreateAccountDialog } from './CreateAccountDialog'

vi.mock('@/auth/session-context', () => ({ useSession: () => ({ maintenance: null }) }))
beforeEach(() => Object.defineProperties(HTMLDialogElement.prototype, {
  showModal: { configurable: true, value(this: HTMLDialogElement) { this.open = true } },
  close: { configurable: true, value(this: HTMLDialogElement) { this.open = false } },
}))
afterEach(() => { cleanup(); vi.restoreAllMocks() })
const setup = () => {
  const onCreated = vi.fn(), onClose = vi.fn()
  render(<MemoryRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
    <CreateAccountDialog onClose={onClose} onCreated={onCreated} />
  </MemoryRouter>)
  const username = screen.getByLabelText('Tên đăng nhập', { exact: true })
  const password = screen.getByLabelText('Mật khẩu', { exact: true })
  const confirmation = screen.getByLabelText('Nhập lại mật khẩu', { exact: true })
  fireEvent.change(username, { target: { value: '  reviewer.new  ' } })
  fireEvent.change(password, { target: { value: 'test-password' } })
  fireEvent.change(confirmation, { target: { value: 'test-password' } })
  return { onCreated, onClose, username, password, confirmation }
}

it('validates confirmation and creates only credentials without assigning privileges', async () => {
  const create = vi.spyOn(adminApi, 'createUser').mockResolvedValue({ id: 'new-id', username: 'reviewer.new' } as User)
  const { onCreated, confirmation } = setup()
  fireEvent.change(confirmation, { target: { value: 'mismatch' } })
  fireEvent.click(screen.getByRole('button', { name: 'Tạo tài khoản' }))
  expect(screen.getByText('Mật khẩu xác nhận không khớp.')).toBeVisible()
  expect(create).not.toHaveBeenCalled()
  expect(confirmation).toHaveFocus()
  fireEvent.change(confirmation, { target: { value: 'test-password' } })
  fireEvent.click(screen.getByRole('button', { name: 'Tạo tài khoản' }))
  expect(await screen.findByText('Đã tạo tài khoản reviewer.new.')).toBeVisible()
  expect(create).toHaveBeenCalledWith('reviewer.new', 'test-password')
  expect(onCreated).toHaveBeenCalledOnce()
  expect(screen.getByRole('link', { name: 'Xem tài khoản' })).toHaveAttribute('href', '/admin/users/new-id')
})

it('clears password fields after failure and keeps the account name with focused server feedback', async () => {
  vi.spyOn(adminApi, 'createUser').mockRejectedValue(new ApiError(422, 'VALIDATION_ERROR', 'Invalid',
    [{ field: 'username', message: 'Tên đăng nhập đã được dùng.' }], 'create-test'))
  const { username, password, confirmation } = setup()
  fireEvent.click(screen.getByRole('button', { name: 'Hiện mật khẩu' }))
  expect(password).toHaveAttribute('type', 'text')
  fireEvent.click(screen.getByRole('button', { name: 'Tạo tài khoản' }))
  expect(await screen.findByText('Tên đăng nhập đã được dùng.')).toBeVisible()
  expect(username).toHaveValue('  reviewer.new  ')
  expect(username).toHaveFocus()
  expect(password).toHaveValue('')
  expect(confirmation).toHaveValue('')
  expect(password).toHaveAttribute('type', 'password')
})
