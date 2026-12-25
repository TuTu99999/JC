import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { ApiError } from '@/api/client'
import { ValidatedForm } from './ValidatedForm'

afterEach(cleanup)

it('blocks blank text, invalid integer and confirmation at their inputs, then submits corrected values', async () => {
  const submit = vi.fn((event: React.FormEvent<HTMLFormElement>) => event.preventDefault())
  render(<ValidatedForm onSubmit={submit}>
    <label>Tên dự án<input name="name" required defaultValue="   " /></label>
    <label>Số ngày<input name="pin_validity_days" type="number" required min="1" max="365" defaultValue="1.5" /></label>
    <label>Mật khẩu mới<input name="new_password" type="password" minLength={10} required defaultValue=" padded-password " /></label>
    <label>Nhập lại<input name="confirmation" type="password" required defaultValue="mismatch" /></label>
    <button>Lưu</button>
  </ValidatedForm>)
  fireEvent.click(screen.getByRole('button', { name: 'Lưu' }))
  expect(submit).not.toHaveBeenCalled()
  expect(screen.getByLabelText('Tên dự án', { exact: true })).toHaveAttribute('aria-invalid', 'true')
  expect(screen.getByLabelText('Tên dự án', { exact: true })).toHaveFocus()
  expect(screen.getByText('Nhập số nguyên hợp lệ.')).toBeVisible()
  expect(screen.getByText('Mật khẩu xác nhận không khớp.')).toBeVisible()
  fireEvent.input(screen.getByLabelText('Tên dự án'), { target: { value: 'Dự án mới' } })
  fireEvent.input(screen.getByLabelText('Số ngày'), { target: { value: '90' } })
  fireEvent.input(screen.getByLabelText('Nhập lại'), { target: { value: ' padded-password ' } })
  fireEvent.click(screen.getByRole('button', { name: 'Lưu' }))
  expect(submit).toHaveBeenCalledOnce()
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  expect(screen.getByLabelText('Mật khẩu mới')).toHaveValue(' padded-password ')
})

it('attaches a nested server error next to the named control and clears it on edit', async () => {
  render(<ValidatedForm error={new ApiError(422, 'VALIDATION_ERROR', 'Invalid', [
    { field: 'profile.email', message: 'Email không hợp lệ.' },
  ])}>
    <label>Email<input name="email" type="email" /></label>
  </ValidatedForm>)
  expect(screen.getByLabelText('Email', { exact: true })).toHaveAccessibleDescription('Email không hợp lệ.')
  expect(screen.getByLabelText('Email', { exact: true })).toHaveFocus()
  fireEvent.input(screen.getByLabelText('Email', { exact: true }), { target: { value: 'tu@example.test' } })
  await waitFor(() => expect(screen.queryByText('Email không hợp lệ.')).not.toBeInTheDocument())
  expect(screen.getByLabelText('Email', { exact: true })).not.toHaveAttribute('aria-invalid')
})

it('rejects hidden characters and a wrong archive confirmation without writing', () => {
  const submit = vi.fn()
  render(<ValidatedForm onSubmit={submit}>
    <label>Tên<input name="name" defaultValue={'A\u200bB'} /></label>
    <label>Xác nhận<input name="username" data-expected="tutu" defaultValue="other" /></label>
    <button>Lưu</button>
  </ValidatedForm>)
  fireEvent.click(screen.getByRole('button', { name: 'Lưu' }))
  expect(submit).not.toHaveBeenCalled()
  expect(screen.getAllByRole('alert')).toHaveLength(2)
  expect(screen.getByText('Nhập đúng tên tài khoản để xác nhận.')).toBeVisible()
})
