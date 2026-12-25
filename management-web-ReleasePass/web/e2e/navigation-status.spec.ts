import { expect, test } from '@playwright/test'

test('personal card has a single navigation entry, real identity and focused tabs on desktop and mobile', async ({ page }) => {
  await page.goto('/')
  await page.getByLabel('Tên đăng nhập').fill('appr1')
  await page.getByLabel('Mật khẩu').fill('releasepass-demo')
  await page.getByRole('button', { name: 'Đăng nhập', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Hàng chờ duyệt', exact: true })).toBeVisible()
  for (const mobile of [false, true]) {
    await page.setViewportSize(mobile ? { width: 390, height: 844 } : { width: 1440, height: 1000 })
    if (mobile) await page.getByRole('button', { name: 'Mở điều hướng' }).click()
    const nav = mobile ? page.getByRole('dialog').getByRole('navigation') : page.getByRole('navigation')
    for (const label of ['Tổng quan', 'Đổi PIN', 'Biên nhận']) await expect(nav.getByRole('link', { name: label, exact: true })).toHaveCount(0)
    const boxes = await Promise.all(['Thẻ của tôi', 'Tài khoản'].map((name) => nav.getByRole('link', { name, exact: true }).boundingBox()))
    expect(Math.abs(boxes[0]!.x - boxes[1]!.x)).toBeLessThan(1)
    expect(Math.abs(boxes[0]!.width - boxes[1]!.width)).toBeLessThan(1)
    await nav.getByRole('link', { name: 'Thẻ của tôi', exact: true }).click()
    const card = page.getByRole('region', { name: 'Thẻ phát hành của bạn', exact: true })
    await expect(card).toBeVisible()
    await expect(card).toContainText('CARD ID')
    await expect(page.getByRole('tab', { name: 'Thông tin thẻ', exact: true })).toHaveAttribute('aria-selected', 'true')
    await expect(page.locator('summary').filter({ hasText: 'Dịch vụ thẻ' })).toHaveCount(0)
    await expect(page.getByText('Thông tin kỹ thuật', { exact: true })).toHaveCount(0)
    await page.getByRole('tab', { name: 'PIN & bảo mật', exact: true }).click()
    await expect(page).toHaveURL(/\/my-card\/pin$/)
    if (!mobile) await expect(nav.getByRole('link', { name: 'Thẻ của tôi', exact: true })).toHaveAttribute('aria-current', 'page')
    await expect(page.getByRole('tab', { name: 'Biên nhận thẻ', exact: true })).toHaveCount(0)
    await page.getByRole('tab', { name: 'Thông tin thẻ', exact: true }).click()
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBe(true)
  }
})

test('admin overview shows global counts, no creation shortcuts and caches a recent directory', async ({ page }) => {
  await page.goto('/')
  await page.getByLabel('Tên đăng nhập').fill('admin')
  await page.getByLabel('Mật khẩu').fill('releasepass-demo')
  await page.getByRole('button', { name: 'Đăng nhập', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Hoạt động gần đây' })).toBeVisible()
  await expect(page.getByRole('banner').getByRole('combobox', { name: 'Dự án', exact: true })).toHaveCount(0)
  const main = page.getByRole('main')
  await expect(main.getByRole('link', { name: 'Tạo tài khoản', exact: true })).toHaveCount(0)
  await expect(main.getByRole('link', { name: 'Cấp thẻ', exact: true })).toHaveCount(0)
  await expect(page.locator('summary').filter({ hasText: 'Dịch vụ thẻ' })).toHaveCount(0)
  let reads = 0
  page.on('request', (request) => { if (new URL(request.url()).pathname === '/api/users') reads++ })
  const nav = page.getByRole('navigation')
  for (const name of ['Lịch sử', 'Giám sát triển khai', 'Chẩn đoán', 'Cấu hình triển khai']) {
    await expect(nav.getByRole('link', { name, exact: true })).toHaveCount(0)
  }
  await nav.getByRole('link', { name: 'Người dùng', exact: true }).click()
  await expect(page.getByRole('table', { name: 'Danh sách tài khoản' })).toBeVisible()
  const first = reads
  expect(first).toBeGreaterThan(0)
  await nav.getByRole('link', { name: 'Tổng quan', exact: true }).click()
  await nav.getByRole('link', { name: 'Người dùng', exact: true }).click()
  await expect(page.getByRole('table', { name: 'Danh sách tài khoản' })).toBeVisible()
  expect(reads).toBe(first)
})
