import { expect, test, type Page } from '@playwright/test'

const deploymentId = '00000000-0000-4000-8000-000000000801'
const path = `/deployments/${deploymentId}/investigation`

async function login(page: Page, username: string) {
  await page.goto('/login')
  await page.getByLabel('Tên đăng nhập', { exact: true }).fill(username)
  await page.getByLabel('Mật khẩu', { exact: true }).fill('releasepass-demo')
  await page.getByRole('button', { name: 'Đăng nhập', exact: true }).click()
  await expect(page).not.toHaveURL(/\/login$/)
  await page.goto(path)
  await expect(page.getByRole('heading', { name: 'Điều tra sự cố', exact: true })).toBeVisible()
}

for (const username of ['dev1', 'appr1']) {
  test(`${username} investigates, reads evidence and downloads one PDF`, async ({ page }) => {
    await login(page, username)
    await page.getByRole('button', { name: 'Điều tra sự cố', exact: true }).click()
    const dialog = page.getByRole('dialog', { name: 'Điều tra sự cố', exact: true })
    await dialog.getByRole('button', { name: 'Bắt đầu điều tra', exact: true }).click()
    await expect(dialog.getByText('Nhập mô tả từ 3 đến 1.000 ký tự.')).toBeVisible()
    await dialog.getByLabel('Sự cố gặp phải').fill('Ứng dụng thoát khi đăng nhập')
    await dialog.getByRole('button', { name: 'Bắt đầu điều tra', exact: true }).click()
    await expect(dialog).not.toBeVisible()
    await expect(page.getByRole('heading', { name: 'Có dấu hiệu lỗi tương thích API, cần xác minh.' })).toBeVisible({ timeout: 15000 })
    await page.getByRole('button', { name: 'Xem Log ứng dụng', exact: true }).click()
    await expect(page.getByRole('dialog', { name: 'Log ứng dụng', exact: true })).toContainText('TEST FIXTURE: NoSuchMethodError')
    await page.getByRole('button', { name: 'Đóng bằng chứng', exact: true }).click()
    const downloadEvent = page.waitForEvent('download')
    await page.getByRole('button', { name: 'Tải báo cáo tổng hợp', exact: true }).click()
    const download = await downloadEvent
    expect(download.suggestedFilename()).toMatch(/^ReleasePass_Bao-cao-su-co_\d{2}-\d{2}-\d{4}_\d{2}-\d{2}-\d{2}_v\d+\.pdf$/)
    await expect(page.getByRole('button', { name: 'Triển khai', exact: true })).toHaveCount(0)
    if (username === 'dev1') {
      await expect(page.getByRole('button', { name: 'Tạo yêu cầu rollback', exact: true })).toBeVisible()
      await page.getByRole('button', { name: 'Tạo yêu cầu rollback', exact: true }).click()
      await expect(page.getByRole('dialog', { name: 'Tạo yêu cầu rollback', exact: true })).toBeVisible()
      await expect(page.getByRole('button', { name: /Ký duyệt/ })).toHaveCount(0)
    } else {
      await expect(page.getByRole('button', { name: 'Tạo yêu cầu rollback', exact: true })).toHaveCount(0)
      await expect(page.getByRole('link', { name: 'Xem yêu cầu rollback', exact: true })).toHaveCount(0)
    }
  })
}

test('creator can cancel a pending investigation', async ({ page }) => {
  await login(page, 'dev1')
  await page.getByRole('button', { name: 'Điều tra sự cố', exact: true }).click()
  await page.getByLabel('Sự cố gặp phải').fill('[pending] Điều tra đang chờ để kiểm tra hủy')
  await page.getByRole('dialog').getByRole('button', { name: 'Bắt đầu điều tra', exact: true }).click()
  await page.getByRole('button', { name: 'Hủy điều tra', exact: true }).click()
  await expect(page.getByRole('status').filter({ hasText: 'Đã hủy' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Tải báo cáo tổng hợp', exact: true })).toHaveCount(0)
})

test('partial evidence remains distinct from a completed investigation on mobile', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await login(page, 'appr1')
  await page.getByRole('button', { name: 'Điều tra sự cố', exact: true }).click()
  await page.getByLabel('Sự cố gặp phải').fill('[missing] Không có log đầy đủ')
  await page.getByRole('dialog').getByRole('button', { name: 'Bắt đầu điều tra', exact: true }).click()
  await expect(page.getByRole('status').filter({ hasText: 'Thiếu một phần dữ liệu' })).toBeVisible({ timeout: 15000 })
  await page.getByText('Thông tin còn thiếu', { exact: false }).click()
  await expect(page.getByText('Chưa có đầy đủ log ứng dụng.', { exact: true })).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
  await page.screenshot({ path: 'test-results/investigation-mobile.png', fullPage: true })
})

test('pure Admin may read but has no create, sign or rollback action', async ({ page }) => {
  await login(page, 'admin')
  await expect(page.getByText('Chưa có báo cáo cho lần triển khai này.', { exact: true })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Điều tra sự cố', exact: true })).toHaveCount(0)
  await expect(page.getByRole('button', { name: /rollback|Ký duyệt|Triển khai/ })).toHaveCount(0)
})

test('Developer has an investigation entry from their deployed request', async ({ page }) => {
  await login(page, 'dev1')
  await page.goto('/requests/00000000-0000-4000-8000-000000000503')
  await page.getByRole('link', { name: 'Điều tra sự cố', exact: true }).click()
  await expect(page).toHaveURL(new RegExp(path + '$'))
})

test('approver opens an investigation straight from the deployments list', async ({ page }) => {
  await login(page, 'appr1')
  await page.getByRole('navigation', { name: 'Điều hướng chính' }).getByRole('link', { name: 'Triển khai', exact: true }).click()
  const list = page.getByRole('table', { name: 'Danh sách triển khai' })
  await list.getByRole('link', { name: /^Điều tra sự cố/ }).first().click()
  await expect(page).toHaveURL(/\/deployments\/[^/]+\/investigation$/)
  await expect(page.getByRole('heading', { name: 'Điều tra sự cố', exact: true })).toBeVisible()
})
