import { expect, type Page } from '@playwright/test'

export async function openAssignedRequest(page: Page, reason: string) {
  const row = page.getByRole('row').filter({ hasText: reason })
  await row.getByRole('link', { name: 'Xem yêu cầu' }).click()
}

export async function openSigningFrame(page: Page) {
  await ensureCardConnection(page)
  await page.getByRole('link', { name: 'Xem và ký duyệt' }).click()
  const next = page.getByRole('button', { name: 'Tiếp tục', exact: true })
  await expect(next).toBeDisabled()
  await expect(page.getByRole('heading', { name: 'Nội dung ký', exact: true })).toHaveCount(0)
  await expect(page.getByRole('region', { name: 'Kết quả ký' })).toHaveCount(0)
  await page.getByRole('checkbox', { name: 'Tôi đã kiểm tra APK' }).check()
  await next.click()
  await expect(page.getByRole('heading', { name: 'Nội dung ký', exact: true })).toBeVisible()
  await expect(page.getByRole('table', { name: 'So sánh APK' })).toHaveCount(0)
  await page.getByRole('button', { name: 'Xác nhận và tiếp tục', exact: true }).click()
  return page.frameLocator('iframe[title="Dịch vụ thẻ ReleasePass"]')
}

export async function signRequest(page: Page) {
  const frame = await openSigningFrame(page)
  const sign = frame.getByRole('button', { name: 'Mô phỏng xác thực PIN và ký duyệt' })
  await expect(sign).toBeEnabled()
  await sign.click()
  await expect(page.getByRole('region', { name: 'Kết quả ký' }).getByRole('heading', { name: 'Ký duyệt thành công', exact: true })).toBeVisible()
}

export async function ensureCardConnection(page: Page) {
  const previous = page.url()
  await page.getByRole('navigation', { name: 'Điều hướng chính' }).getByRole('link', { name: 'Thẻ của tôi', exact: true }).click()
  await expect(page.getByRole('tab', { name: 'Thông tin thẻ', exact: true })).toBeVisible()
  const connect = page.getByRole('button', { name: 'Kết nối thẻ', exact: true })
  await expect(connect.or(page.getByText('Đã nhận diện thẻ của bạn', { exact: true }))).toBeVisible()
  if (await connect.isVisible()) await connect.click()
  await expect(page.getByText('Đã nhận diện thẻ của bạn', { exact: true })).toBeVisible()
  if (page.url() !== previous) {
    await page.evaluate((url) => { history.pushState(null, '', url); dispatchEvent(new PopStateEvent('popstate')) }, previous)
  }
}
