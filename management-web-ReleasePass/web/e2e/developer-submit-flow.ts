import { expect, type Page } from '@playwright/test'
import { ensureCardConnection } from './signing-flow'

export async function confirmDeveloperSubmission(page: Page, action: 'submit' | 'resubmit' = 'submit') {
  await expect(page.getByRole('heading', { name: 'Chi tiết yêu cầu', exact: true })).toBeVisible()
  await ensureCardConnection(page)
  await page.getByRole('button', { name: action === 'submit' ? 'Ký xác nhận và gửi duyệt' : 'Gửi lại', exact: true }).click()
  const dialog = page.getByRole('dialog', { name: 'Xác nhận gửi duyệt' })
  await expect(dialog).toBeVisible()
  const frame = dialog.frameLocator('iframe')
  const source = await dialog.locator('iframe').getAttribute('src')
  const operationId = new URL(source!, page.url()).searchParams.get('op')
  const requestId = new URL(page.url()).pathname.split('/').at(-1)
  const verified = page.waitForResponse(async (response) => response.url().endsWith('/api/release-requests/' + requestId)
    && response.request().method() === 'GET' && response.ok() && (await response.json()).developer_confirmation?.operation_id === operationId)
  await frame.getByRole('button', { name: 'Mô phỏng PIN và ký xác nhận gửi duyệt', exact: true }).click()
  await expect(dialog.getByText('Đã ký xác nhận và gửi duyệt.', { exact: true })).toBeVisible()
  await dialog.getByRole('button', { name: 'Đóng', exact: true }).last().click()
  await expect(page.getByText('Đã ký xác nhận', { exact: true })).toBeVisible()
  return await (await verified).json() as import('../src/types/phase-one').ReleaseRequest
}
