import { expect, test } from '@playwright/test'

for (const width of [1440, 390]) test(`user directory pages ten records and resets its filter at ${width}px`, async ({ page }) => {
  await page.setViewportSize({ width, height: 1000 })
  await page.goto('/')
  await page.getByLabel('Tên đăng nhập').fill('admin')
  await page.getByLabel('Mật khẩu').fill('releasepass-demo')
  const login = page.waitForResponse((response) => response.url().endsWith('/api/auth/login') && response.ok())
  await page.getByRole('button', { name: 'Đăng nhập', exact: true }).click()
  const { token } = await (await login).json() as { token: string }
  await expect(page.getByRole('heading', { name: /^(Tổng quan|Yêu cầu phát hành|Hàng chờ duyệt)$/ })).toBeVisible()
  const statuses = await page.evaluate(async (token) => {
    const statuses: number[] = []
    for (let i = 1; i <= 21; i++) {
      const response = await fetch('/api/users', { method: 'POST', headers: {
        Authorization: 'Bearer ' + token, 'Content-Type': 'application/json', 'Idempotency-Key': crypto.randomUUID(),
      }, body: JSON.stringify({ username: 'paged-user-' + String(i).padStart(2, '0'), password: 'releasepass-demo' }) })
      statuses.push(response.status)
    }
    return statuses
  }, token)
  expect(statuses.every((status) => status >= 200 && status < 300)).toBe(true)
  if (width < 768) await page.getByRole('button', { name: 'Mở điều hướng', exact: true }).click()
  await page.getByRole('navigation', { name: 'Điều hướng chính' }).getByRole('link', { name: 'Người dùng', exact: true }).click()
  const search = page.getByLabel('Tìm theo tên tài khoản')
  await search.fill('paged-user-')
  const rows = width < 768
    ? page.getByRole('list', { name: 'Danh sách tài khoản' }).locator(':scope > li')
    : page.getByRole('table', { name: 'Danh sách tài khoản' }).locator('tbody > tr')
  const pager = page.getByRole('navigation', { name: 'Phân trang người dùng' })
  await expect(rows).toHaveCount(10)
  await expect(rows.first()).toContainText('paged-user-01')
  await pager.getByRole('button', { name: 'Trang sau' }).click()
  await expect(rows.first()).toContainText('paged-user-11')
  await expect(rows).toHaveCount(10)
  await pager.getByRole('button', { name: 'Trang sau' }).click()
  await expect(rows).toHaveCount(1)
  await expect(rows.first()).toContainText('paged-user-21')
  await expect(pager.getByRole('button', { name: 'Trang sau' })).toBeDisabled()
  await search.fill('paged-user-01')
  await expect(rows).toHaveCount(1)
  await expect(rows.first()).toContainText('paged-user-01')
  await expect(pager).toHaveCount(0)
  await search.fill('paged-user-')
  await expect(rows).toHaveCount(10)
  await expect(rows.first()).toContainText('paged-user-01')
  await expect(pager.getByRole('button', { name: 'Trang trước' })).toBeDisabled()
})
