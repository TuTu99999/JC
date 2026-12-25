import { createHash } from 'node:crypto'
import { readFile } from 'node:fs/promises'
import { expect, test } from '@playwright/test'

test('downloads the sample APK and authenticated project CSV', async ({ page }) => {
  await page.goto('/')
  await page.getByLabel('Tên đăng nhập').fill('dev1')
  await page.getByLabel('Mật khẩu').fill('releasepass-demo')
  await page.getByRole('button', { name: 'Đăng nhập' }).click()
  const nav = page.getByRole('navigation', { name: 'Điều hướng chính' })

  await nav.getByRole('link', { name: 'Kho APK' }).click()
  const fixturesUrl = new URL('../../backend/tests/fixtures/apk/fixtures.json', import.meta.url)
  const [item] = JSON.parse(await readFile(fixturesUrl, 'utf8')) as { version_name: string; sha256: string }[]
  const row = page.getByRole('row').filter({ hasText: item.version_name })
  const apkRequest = page.waitForRequest((request) => /\/api\/artifacts\/[^/]+\/download$/.test(request.url()))
  const apkDownload = page.waitForEvent('download')
  await row.getByRole('button', { name: item.version_name, exact: true }).click()
  const detail = page.getByRole('dialog', { name: 'Chi tiết APK' })
  await detail.getByRole('button', { name: 'Tải APK' }).click()
  const apk = await apkDownload
  expect(await apk.failure()).toBeNull()
  expect((await (await apkRequest).allHeaders()).authorization).toMatch(/^Bearer /)
  expect(createHash('sha256').update(await readFile(await apk.path())).digest('hex')).toBe(item.sha256)

  await detail.getByRole('button', { name: 'Đóng' }).click()
  // History is off the developer menu, but its direct link still works for export.
  await expect(nav.getByRole('link', { name: 'Lịch sử' })).toHaveCount(0)
  await page.goto(page.url().replace(/\/artifacts.*$/, '/history'))
  const history = page.getByRole('region', { name: 'Dòng thời gian phát hành' })
  await expect(history.getByText('Cấp lượt duyệt', { exact: false }).first()).toBeVisible()
  await expect(history.getByRole('link', { name: 'Chuẩn bị triển khai' }).first()).toBeVisible()
  await history.getByLabel('Hành động').selectOption('ROLLBACK')
  await expect(history.getByText('Không có sự kiện khớp bộ lọc.')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Tải CSV', exact: true })).toBeEnabled()
  const [projectId] = new URL(page.url()).pathname.split('/').slice(2, 3)
  const csvRequest = page.waitForRequest((request) => new URL(request.url()).pathname === `/api/projects/${projectId}/history.csv`)
  const csvDownload = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Tải CSV' }).click()
  const csv = await csvDownload
  expect(await csv.failure()).toBeNull()
  const request = await csvRequest
  expect(new URL(request.url()).search).toBe('')
  expect((await request.allHeaders()).authorization).toMatch(/^Bearer /)
  expect(await readFile(await csv.path(), 'utf8')).toContain(item.sha256)
})
