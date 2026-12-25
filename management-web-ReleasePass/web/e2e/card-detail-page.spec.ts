import { expect, test, type Page } from '@playwright/test'

async function login(page: Page, username = 'admin') {
  await page.goto('/login')
  await page.getByLabel('Tên đăng nhập').fill(username)
  await page.getByLabel('Mật khẩu', { exact: true }).fill('releasepass-demo')
  await page.getByRole('button', { name: 'Đăng nhập', exact: true }).click()
  await expect(page.getByRole('heading', { name: /^(Tổng quan|Yêu cầu phát hành|Hàng chờ duyệt)$/ })).toBeVisible()
}

async function openCards(page: Page) {
  const navigation = page.getByRole('navigation', { name: 'Điều hướng chính' })
  if (!await navigation.isVisible()) await page.getByRole('button', { name: 'Mở điều hướng' }).click()
  await navigation.getByRole('link', { name: 'Quản lý thẻ', exact: true }).click()
  await page.getByRole('button', { name: 'Xem chi tiết appr1', exact: true }).click()
  await expect(page).toHaveURL(/\/admin\/cards\/[^/?]+$/)
  return page.getByRole('region', { name: 'Chi tiết thẻ', exact: true })
}

for (const width of [1440, 390]) test(`card has its own page, persistent tabs and working actions at ${width}px`, async ({ page }) => {
  await page.setViewportSize({ width, height: 1000 })
  await login(page)
  const detail = await openCards(page)
  const address = page.url()
  await expect(page.getByRole('dialog')).toHaveCount(0)
  await expect(detail.getByRole('heading', { level: 1 })).toBeVisible()
  await expect(detail.getByRole('region', { name: 'Hiệu lực thẻ', exact: true })).toBeVisible()
  const bounds = await detail.boundingBox()
  expect(bounds!.x).toBeLessThan(width / 2)
  expect(bounds!.width).toBeGreaterThan(width * 0.55)
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBe(true)
  await page.screenshot({ path: `../.runtime/card-detail-${width}.png`, fullPage: true })

  await detail.getByRole('tab', { name: 'Thông tin', exact: true }).focus()
  await page.keyboard.press('ArrowRight')
  await expect(detail.getByRole('tab', { name: 'Hồ sơ & ảnh', exact: true })).toHaveAttribute('aria-selected', 'true')
  await page.keyboard.press('ArrowRight')
  await expect(detail.getByRole('tab', { name: 'Chính sách', exact: true })).toHaveAttribute('aria-selected', 'true')
  await page.reload()
  await expect(detail.getByRole('tab', { name: 'Chính sách', exact: true })).toHaveAttribute('aria-selected', 'true')
  const policy = detail.getByRole('form', { name: 'Chu kỳ PIN', exact: true })
  await policy.getByLabel('Số ngày hiệu lực PIN').fill('0')
  await policy.getByRole('button', { name: 'Lưu chu kỳ PIN', exact: true }).click()
  await expect(policy.getByLabel('Số ngày hiệu lực PIN')).toHaveAttribute('aria-invalid', 'true')
  await policy.getByLabel('Số ngày hiệu lực PIN').fill('90')
  const saved = page.waitForResponse((response) => response.url().endsWith('/pin-policy') && response.ok())
  await policy.getByRole('button', { name: 'Lưu chu kỳ PIN', exact: true }).click()
  expect(await (await saved).json()).toMatchObject({ pin_validity_days: 90 })

  await detail.getByRole('button', { name: 'Thu hồi thẻ', exact: true }).click()
  const confirmation = page.getByRole('dialog', { name: 'Thu hồi thẻ', exact: true })
  await confirmation.getByRole('button', { name: 'Hủy', exact: true }).click()
  await expect(confirmation).not.toBeVisible()
  await detail.getByRole('tab', { name: 'Thông tin', exact: true }).click()
  await expect(detail.getByText('Chu kỳ 90 ngày', { exact: true })).toBeVisible()
  await detail.getByRole('tab', { name: 'Lịch sử', exact: true }).click()
  await expect(detail.getByRole('heading', { name: 'Lịch sử thẻ', exact: true })).toBeVisible()

  await detail.getByRole('link', { name: 'Quản lý thẻ', exact: true }).click()
  await expect(page).toHaveURL(/\/admin\/cards$/)
  await expect(page.getByRole(width < 768 ? 'list' : 'table', { name: 'Danh sách thẻ', exact: true })).toBeVisible()
  await page.goBack()
  await expect(page).toHaveURL(new RegExp(address.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')))
  await expect(detail).toBeVisible()
})

test('existing query links preserve card, tab, profile change and owner filter', async ({ page }) => {
  await login(page)
  await openCards(page)
  const card = new URL(page.url()).pathname.split('/').pop()!
  await page.evaluate((id) => {
    history.pushState(null, '', `/admin/cards?card=${id}&tab=recovery&owner_query=appr1`)
    dispatchEvent(new PopStateEvent('popstate'))
  }, card)
  await expect(page).toHaveURL(new RegExp(`/admin/cards/${card}\\?tab=recovery&owner_query=appr1$`))
  const detail = page.getByRole('region', { name: 'Chi tiết thẻ', exact: true })
  await expect(detail.getByRole('tab', { name: 'Quên PIN', exact: true })).toHaveAttribute('aria-selected', 'true')
  await detail.getByRole('tab', { name: 'Mở khóa thẻ', exact: true }).click()
  await expect(detail.getByRole('tab', { name: 'Mở khóa thẻ', exact: true })).toHaveAttribute('aria-selected', 'true')
  await detail.getByRole('link', { name: 'Quản lý thẻ', exact: true }).click()
  await expect(page).toHaveURL(/\/admin\/cards\?owner_query=appr1$/)
  await page.evaluate(() => { history.pushState(null, '', '/admin/cards/nonexistent-card'); dispatchEvent(new PopStateEvent('popstate')) })
  await expect(page.getByRole('heading', { name: 'Không tìm thấy thẻ', exact: true })).toBeVisible()
})

for (const username of ['dev1', 'appr1']) test(`${username} cannot open Admin card details directly`, async ({ page }) => {
  await login(page, username)
  await page.evaluate(() => { history.pushState(null, '', '/admin/cards/any-card'); dispatchEvent(new PopStateEvent('popstate')) })
  await expect(page.getByRole('heading', { name: '403 — Không có quyền truy cập', exact: true })).toBeVisible()
  await expect(page.getByRole('region', { name: 'Chi tiết thẻ', exact: true })).toHaveCount(0)
})
