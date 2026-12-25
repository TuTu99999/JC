import { cleanup, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { useState } from 'react'
import { Button } from './Button'
import { ConfirmDialog } from './ConfirmDialog'
import { CopyId } from './CopyId'
import { DataTable } from './DataTable'

beforeEach(() => {
  // jsdom has no modal top layer. Playwright exercises native modality and Escape.
  Object.defineProperties(HTMLDialogElement.prototype, {
    showModal: { configurable: true, value(this: HTMLDialogElement) { this.open = true } },
    close: { configurable: true, value(this: HTMLDialogElement) { this.open = false } },
  })
})
afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

it('activates a button from the keyboard and announces its loading label while disabled', async () => {
  const user = userEvent.setup()
  const action = vi.fn()
  const { rerender } = render(<Button onClick={action}>Lưu</Button>)
  await user.tab()
  expect(screen.getByRole('button', { name: 'Lưu' })).toHaveFocus()
  await user.keyboard(' ')
  expect(action).toHaveBeenCalledTimes(1)
  rerender(<Button loading loadingLabel="Đang lưu…" onClick={action}>Lưu</Button>)
  const pending = screen.getByRole('button', { name: 'Đang lưu…' })
  expect(pending).toBeDisabled()
  expect(pending).toHaveAttribute('aria-busy', 'true')
  await user.click(pending)
  expect(action).toHaveBeenCalledTimes(1)
})

it('describes the confirmation, focuses cancellation and restores the opening control', async () => {
  const user = userEvent.setup()
  const confirm = vi.fn()
  function Example() {
    const [open, setOpen] = useState(false)
    return <>
      <Button onClick={() => setOpen(true)}>Mở xác nhận</Button>
      <ConfirmDialog open={open} onClose={() => setOpen(false)} action="Thu hồi thẻ"
        subject="Thẻ của Minh Anh" consequence="Thẻ sẽ mất quyền ký." reasonLabel="Lý do"
        onConfirm={(reason) => { confirm(reason); setOpen(false) }} />
    </>
  }
  render(<Example />)
  const trigger = screen.getByRole('button', { name: 'Mở xác nhận' })
  await user.tab()
  await user.keyboard('{Enter}')
  const dialog = screen.getByRole('dialog', { name: 'Thu hồi thẻ' })
  expect(dialog).toHaveAccessibleDescription(/Thẻ của Minh Anh.*Thẻ sẽ mất quyền ký/)
  expect(within(dialog).getByRole('button', { name: 'Hủy' })).toHaveFocus()
  await user.tab({ shift: true })
  await user.keyboard('Thu nghiem')
  await user.tab()
  await user.tab()
  await user.keyboard('{Enter}')
  expect(confirm).toHaveBeenCalledWith('Thu nghiem')
  expect(trigger).toHaveFocus()
})

it('reveals an ID by keyboard and copies its complete value with a live result', async () => {
  const user = userEvent.setup()
  const identifier = 'releasepass-mock-0000000001'
  const clipboard = vi.spyOn(navigator.clipboard, 'writeText').mockResolvedValue(undefined)
  render(<CopyId label="mã triển khai" value={identifier} />)
  await user.tab()
  await user.keyboard('{Enter}')
  expect(screen.getByText(identifier)).toBeVisible()
  await user.tab()
  expect(screen.getByRole('button', { name: 'Sao chép mã triển khai' })).toHaveFocus()
  await user.keyboard('{Enter}')
  expect(clipboard).toHaveBeenCalledWith(identifier)
  expect(screen.getByRole('status')).toHaveTextContent('Đã sao chép')
})

it('sorts from the keyboard, exposes the sort direction and paginates without losing order', async () => {
  const user = userEvent.setup()
  const rows = ['B', 'A', 'C']
  render(<DataTable label="APK" rows={rows} columns={[{
    id: 'name', label: 'Tên', render: (row) => row, compare: (a, b) => a.localeCompare(b),
  }]} rowKey={(row) => row} pageSize={1} />)
  const table = within(screen.getByRole('table', { name: 'APK' }))
  await user.tab()
  expect(table.getByRole('button', { name: 'Tên' })).toHaveFocus()
  await user.keyboard('{Enter}')
  expect(table.getByRole('columnheader', { name: 'Tên' })).toHaveAttribute('aria-sort', 'ascending')
  expect(table.getByRole('cell')).toHaveTextContent('A')
  const next = screen.getByRole('button', { name: 'Trang sau' })
  next.focus()
  await user.keyboard('{Enter}')
  expect(table.getByRole('cell')).toHaveTextContent('B')
  expect(screen.getByRole('status')).toHaveTextContent('Trang 2 / 3')
  await user.keyboard('{Enter}')
  expect(next).toBeDisabled()
})
