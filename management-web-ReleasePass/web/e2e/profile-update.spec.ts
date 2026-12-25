import { expect, test, type Page } from '@playwright/test'
import { signOut } from './sign-out'

async function login(page: Page, username: string) {
  if (page.url() === 'about:blank') await page.goto('/login')
  await page.getByLabel('Tên đăng nhập').fill(username)
  await page.getByLabel('Mật khẩu', { exact: true }).fill('releasepass-demo')
  await page.getByRole('button', { name: 'Đăng nhập', exact: true }).click()
  await expect(page.getByRole('heading', { name: /^(Tổng quan|Hàng chờ duyệt|Yêu cầu phát hành)$/ })).toBeVisible()
}

async function navigate(page: Page, label: string) {
  const link = page.getByRole('navigation').getByRole('link', { name: label, exact: true })
  if (!await link.isVisible()) await page.getByRole('button', { name: 'Mở điều hướng' }).click()
  await link.click()
}

for (const width of [1440, 390]) {
  test(`Owner edits profile with card consent; Admin only views at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 1000 })
    await login(page, 'admin')
    await navigate(page, 'Quản lý thẻ')
    if (width === 1440) {
      const table = page.getByRole('table', { name: 'Danh sách thẻ', exact: true })
      expect(await table.locator('th, td').evaluateAll((cells) => cells.every((cell) => getComputedStyle(cell).textAlign === 'center'))).toBe(true)
    }
    await page.getByRole('button', { name: 'Xem chi tiết appr1', exact: true }).click()
    const card = page.getByRole('region', { name: 'Chi tiết thẻ', exact: true })
    await card.getByRole('tab', { name: 'Hồ sơ & ảnh', exact: true }).click()
    await expect(card.getByText('appr1@example.invalid', { exact: true })).toBeVisible()
    await expect(card.locator('form, input, textarea')).toHaveCount(0)
    await expect(card.getByRole('button', { name: /Sửa hồ sơ|Gửi cập nhật|Tạo phiên sửa hồ sơ/ })).toHaveCount(0)
    await signOut(page)

    await login(page, 'appr1')
    await navigate(page, 'Thẻ của tôi')
    await page.getByRole('tab', { name: 'Hồ sơ', exact: true }).click()
    await page.getByRole('button', { name: 'Sửa hồ sơ', exact: true }).click()
    const editor = page.getByRole('region', { name: 'Sửa hồ sơ của tôi', exact: true })
    await expect(editor.getByLabel('Mã nhân viên', { exact: true })).toHaveAttribute('readonly', '')
    await expect(editor.getByRole('button', { name: 'Tiếp tục', exact: true })).toBeDisabled()
    await editor.getByLabel('Họ tên', { exact: true }).fill('Nguyễn Minh Anh')
    await editor.getByLabel('Chức vụ', { exact: true }).fill('Trưởng nhóm')
    await editor.getByRole('button', { name: 'Tiếp tục', exact: true }).click()
    await expect(page.getByRole('heading', { name: 'Xác nhận cập nhật hồ sơ', exact: true })).toBeVisible()
    await expect(page.getByText('Chờ chủ thẻ xác nhận PIN', { exact: true })).toBeVisible()
    await page.getByRole('link', { name: 'Về hồ sơ', exact: true }).click()
    const pending = page.getByRole('region', { name: 'Cập nhật hồ sơ chờ xác nhận', exact: true })
    await expect(pending.getByRole('link', { name: 'Xem và xác nhận', exact: true })).toBeVisible()
    await expect(page.getByText('Nguyễn Minh Anh', { exact: true })).toHaveCount(0)
    await pending.getByRole('link', { name: 'Xem và xác nhận', exact: true }).click()
    await page.getByRole('button', { name: 'Xác nhận PIN và lưu', exact: true }).click()
    const frame = page.frameLocator('iframe[src*="/frame/profile-consent?"]')
    await frame.getByRole('button', { name: 'Xác nhận PIN — mô phỏng completed', exact: true }).click()
    await expect(page.getByText('Đã áp dụng thay đổi hồ sơ', { exact: true })).toBeVisible()
    await page.getByRole('link', { name: 'Về hồ sơ', exact: true }).click()
    const synced = page.getByRole('heading', { name: 'Bản đã đồng bộ', exact: true }).locator('xpath=ancestor::section[1]')
    await expect(synced.getByText('Nguyễn Minh Anh', { exact: true })).toBeVisible()
    await expect(synced.getByText('Trưởng nhóm', { exact: true })).toBeVisible()
    await expect(page.getByRole('region', { name: 'Cập nhật hồ sơ chờ xác nhận' })).toHaveCount(0)
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBe(true)

    await signOut(page)
    await login(page, 'appr2')
    await navigate(page, 'Thẻ của tôi')
    await page.getByRole('tab', { name: 'Hồ sơ', exact: true }).click()
    await expect(page.getByRole('heading', { name: 'Bản đã đồng bộ', exact: true })).toBeVisible()
    await expect(page.getByText('Nguyễn Minh Anh', { exact: true })).toHaveCount(0)

    await signOut(page)
    await login(page, 'admin')
    await navigate(page, 'Quản lý thẻ')
    await page.getByRole('button', { name: 'Xem chi tiết appr1', exact: true }).click()
    await card.getByRole('tab', { name: 'Hồ sơ & ảnh', exact: true }).click()
    const adminProfile = card.getByRole('tabpanel', { name: 'Hồ sơ & ảnh', exact: true })
    await expect(adminProfile.getByText('Nguyễn Minh Anh', { exact: true })).toBeVisible()
    await expect(adminProfile.getByText('Trưởng nhóm', { exact: true })).toBeVisible()
  })
}
