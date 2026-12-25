import { expect, test, type Page } from '@playwright/test'

const request = '/requests/00000000-0000-4000-8000-000000000501'

async function login(page: Page, username: string) {
  await page.goto('/login')
  await page.getByLabel('Tên đăng nhập', { exact: true }).fill(username)
  await page.getByLabel('Mật khẩu', { exact: true }).fill('releasepass-demo')
  await page.getByRole('button', { name: 'Đăng nhập', exact: true }).click()
  await expect(page.getByRole('navigation', { name: 'Điều hướng chính' })).toBeVisible()
}

test('developer sees GitHub builds, links their account and syncs', async ({ page }) => {
  await login(page, 'dev1')
  await page.getByRole('navigation', { name: 'Điều hướng chính' }).getByRole('link', { name: 'Kho APK' }).click()
  const panel = page.getByRole('region', { name: 'Bản build từ GitHub' })
  await expect(panel.getByRole('list', { name: 'Các lần build gần đây' })).toBeHidden()
  await panel.getByText('Các lần build gần đây · 3').click()
  const builds = panel.getByRole('list', { name: 'Các lần build gần đây' })
  await expect(builds.getByRole('listitem')).toHaveCount(3)
  await expect(builds).toContainText('APK không khớp chính sách APK')
  await expect(page.getByRole('table', { name: 'Danh sách APK' }).getByRole('link', { name: /CI · d4e5f6a/ }))
    .toHaveAttribute('href', /actions\/runs\/9101$/)

  await panel.getByRole('button', { name: 'Cài đặt GitHub' }).click()
  const dialog = page.getByRole('dialog', { name: 'Cài đặt GitHub' })
  await dialog.getByLabel('Tài khoản GitHub của bạn').fill('NewName')
  const saved = page.waitForRequest((entry) => entry.url().endsWith('/ci/me') && entry.method() === 'PUT')
  await dialog.getByRole('button', { name: 'Lưu' }).click()
  expect((await saved).postDataJSON()).toEqual({ github_login: 'NewName' })
  await expect(panel).toContainText('bạn là newname')

  const synced = page.waitForResponse((entry) => entry.url().endsWith('/ci/sync'))
  await panel.getByRole('button', { name: 'Đồng bộ ngay' }).click()
  expect((await synced).ok()).toBe(true)
})

test('approver compares the installed and proposed commits', async ({ page }) => {
  await login(page, 'appr1')
  await page.goto(request + '/compare')
  const provenance = page.getByRole('region', { name: 'Nguồn gốc bản build' })
  await expect(provenance.getByRole('table', { name: 'So sánh nguồn gốc' })).toContainText('Thêm màn hình thanh toán')
  await expect(provenance.getByRole('link', { name: 'Xem thay đổi code trên GitHub' }))
    .toHaveAttribute('href', /github\.com\/TuTu99999\/Smart-Card\/compare\/a1b2c3d0+\.\.\.d4e5f6a1+$/)
})
