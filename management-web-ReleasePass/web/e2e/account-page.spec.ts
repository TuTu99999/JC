import { signOut } from './sign-out'
import { expect, test } from '@playwright/test'

for (const username of ['admin', 'dev1', 'appr1']) {
  test(`${username} has a dedicated account page without duplicate dropdown actions`, async ({ page }) => {
    await page.goto('/')
    await page.getByLabel('Tên đăng nhập').fill(username)
    await page.getByLabel('Mật khẩu', { exact: true }).fill('releasepass-demo')
    await page.getByRole('button', { name: 'Đăng nhập', exact: true }).click()
    await page.getByRole('navigation').getByRole('link', { name: 'Tài khoản', exact: true }).click()
    await expect(page.getByRole('heading', { name: 'Tài khoản', exact: true })).toBeVisible()
    await expect(page.getByRole('heading', { name: username, exact: true })).toBeVisible()
    await expect(page.getByRole('banner').locator('summary')).toHaveCount(0)
    await expect(page.getByRole('button', { name: 'Thông tin tài khoản', exact: true })).toHaveCount(0)
    await expect(page.getByRole('button', { name: 'Đăng xuất', exact: true })).toBeVisible()
    await page.keyboard.press('Escape')
    await page.getByRole('link', { name: 'Đổi mật khẩu', exact: true }).click()
    await expect(page.getByRole('heading', { name: 'Đổi mật khẩu', exact: true })).toBeVisible()
    await expect(page.locator('iframe[src*="/frame/status"]')).toHaveCount(0)
  })
}

test('Admin only approves and owner chooses the new PIN in the local frame', async ({ page }) => {
  async function login(username: string) {
    if (page.url() === 'about:blank') await page.goto('/login')
    await page.getByLabel('Tên đăng nhập').fill(username)
    await page.getByLabel('Mật khẩu', { exact: true }).fill('releasepass-demo')
    await page.getByRole('button', { name: 'Đăng nhập', exact: true }).click()
    await expect(page.getByRole('navigation', { name: 'Điều hướng chính' })).toBeVisible()
  }
  async function logout() {
    await signOut(page)
    await expect(page.getByRole('heading', { name: 'Đăng nhập', exact: true })).toBeVisible()
  }
  await login('appr1')
  await page.getByRole('navigation').getByRole('link', { name: 'Thẻ của tôi', exact: true }).click()
  await page.getByRole('tab', { name: 'PIN & bảo mật', exact: true }).click()
  await page.getByRole('link', { name: /Quên PIN/ }).click()
  await page.getByLabel('Lý do yêu cầu', { exact: true }).fill('Owner forgot PIN')
  await page.getByRole('button', { name: 'Gửi yêu cầu đặt lại PIN', exact: true }).click()
  await expect(page.getByText('Chờ Admin duyệt', { exact: true })).toBeVisible()
  await logout(); await login('admin')
  await page.getByRole('navigation').getByRole('link', { name: 'Quản lý thẻ', exact: true }).click()
  await page.getByRole('button', { name: 'Xem chi tiết appr1', exact: true }).click()
  const drawer = page.getByRole('region', { name: 'Chi tiết thẻ', exact: true })
  await drawer.getByRole('tab', { name: 'Quên PIN', exact: true }).click()
  await expect(drawer.locator('input[type=password]')).toHaveCount(0)
  await expect(drawer.locator('iframe')).toHaveCount(0)
  await drawer.getByRole('button', { name: 'Duyệt đặt lại PIN', exact: true }).click()
  await expect(drawer.getByText('Đã duyệt', { exact: true })).toBeVisible()
  await page.keyboard.press('Escape')
  await logout(); await login('appr1')
  await page.getByRole('navigation').getByRole('link', { name: 'Thẻ của tôi', exact: true }).click()
  await page.getByRole('tab', { name: 'PIN & bảo mật', exact: true }).click()
  await page.getByRole('link', { name: /Quên PIN/ }).click()
  await page.getByRole('button', { name: 'Tự đặt PIN mới', exact: true }).click()
  const frame = page.frameLocator('iframe[src*="/frame/reset-pin?"]')
  await frame.getByRole('button', { name: 'Mô phỏng đổi PIN', exact: true }).click()
  await expect(page.getByText('Đã đặt PIN mới. Hồ sơ và ảnh được giữ nguyên.', { exact: true })).toBeVisible()
})
