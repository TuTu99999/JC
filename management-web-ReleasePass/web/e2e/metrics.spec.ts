import { expect, test } from '@playwright/test'

test('admin reads weekly release metrics as charts and as a table', async ({ page }) => {
  await page.goto('/login')
  await page.getByLabel('Tên đăng nhập', { exact: true }).fill('admin')
  await page.getByLabel('Mật khẩu', { exact: true }).fill('releasepass-demo')
  await page.getByRole('button', { name: 'Đăng nhập', exact: true }).click()
  const nav = page.getByRole('navigation', { name: 'Điều hướng chính' })
  // Metrics live per project only, not as an admin-wide page.
  await expect(nav.getByRole('link', { name: 'Chỉ số phát hành' })).toHaveCount(0)
  await nav.getByRole('link', { name: 'Dự án', exact: true }).click()
  await page.getByRole('link', { name: 'P1-Demo', exact: true }).click()
  await page.getByRole('tab', { name: 'Chỉ số', exact: true }).click()
  const tiles = page.getByRole('region', { name: 'Chỉ số tổng hợp' })
  for (const label of ['Tần suất phát hành', 'Thời gian chờ duyệt', 'Tỉ lệ triển khai lỗi', 'Thời gian khôi phục']) {
    await expect(tiles.getByText(label, { exact: true })).toBeVisible()
  }
  await expect(page.getByRole('img', { name: /theo tuần/ })).toHaveCount(4)
  await page.getByRole('img', { name: /số lần phát hành/i }).hover({ position: { x: 200, y: 100 } })
  await expect(page.getByRole('tooltip')).toContainText('Tuần')
  const metrics = page.waitForResponse((entry) => entry.url().includes('/release-metrics?weeks=4'))
  await page.getByRole('radio', { name: '4 tuần' }).click()
  await metrics
  await page.getByLabel('Xem dạng bảng').check()
  await expect(page.getByRole('table', { name: 'Chỉ số theo tuần' }).getByRole('row')).toHaveCount(5)
})
