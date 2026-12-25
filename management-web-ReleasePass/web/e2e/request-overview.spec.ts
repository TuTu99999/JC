import { expect, test } from '@playwright/test'

const requestId = '00000000-0000-4000-8000-000000000501'

for (const [username, width] of [['dev1', 1440], ['appr1', 1440], ['admin', 1440], ['appr2', 1440], ['appr1', 390]] as const) {
  test(`request overview shows correct information and actions for ${username} at ${width}px`, async ({ page, context }) => {
    await page.setViewportSize({ width, height: 960 })
    await page.goto('/login')
    await page.getByLabel('Tên đăng nhập', { exact: true }).fill(username)
    await page.getByLabel('Mật khẩu', { exact: true }).fill('releasepass-demo')
    await page.getByRole('button', { name: 'Đăng nhập', exact: true }).click()
    await expect(page.getByRole('heading', { name: /^(Tổng quan|Yêu cầu phát hành|Hàng chờ duyệt)$/ })).toBeVisible()
    const fetched = page.waitForResponse((response) => response.url().endsWith('/api/release-requests/' + requestId) && response.ok())
    await page.goto('/requests/' + requestId)
    const request = await (await fetched).json() as { id: string; reason: string; created_at: number }
    const information = page.getByRole('region', { name: 'Thông tin yêu cầu', exact: true })
    const value = (label: string) => information.getByText(label, { exact: true }).locator('..').locator('dd')
    await expect(value('Môi trường')).toHaveText('staging')
    await expect(value('Thiết bị')).toHaveText('Android staging')
    await expect(value('Người tạo')).toHaveText('dev1')
    await expect(value('Người duyệt')).toHaveText('appr1')
    const summary = page.getByRole('region', { name: 'Tóm tắt yêu cầu', exact: true })
    await expect(summary.getByText(request.reason, { exact: true })).toBeVisible()
    await expect(value('Tạo lúc').locator('time')).toHaveAttribute('datetime', new Date(request.created_at * 1000).toISOString())
    await expect(page.getByTitle(request.id, { exact: true }).first()).toBeVisible()
    await expect(page.getByRole('heading', { name: 'APK', exact: true })).toHaveCount(0)
    await expect(page.getByRole('heading', { name: 'Lượt duyệt', exact: true })).toHaveCount(0)
    await expect(page.getByText(/^Revision /)).toHaveCount(0)
    await expect(page.getByRole('heading', { name: 'Hoạt động mới nhất', exact: true })).toHaveCount(0)
    const actions = summary.getByRole('group', { name: 'Thao tác yêu cầu phát hành' })
    await expect(actions.getByRole('link', { name: 'Xem và ký duyệt', exact: true })).toHaveCount(username === 'appr1' ? 1 : 0)
    await expect(actions.getByRole('button', { name: 'Từ chối', exact: true })).toHaveCount(username === 'appr1' ? 1 : 0)
    await expect(actions.getByRole('button', { name: 'Rút yêu cầu', exact: true })).toHaveCount(username === 'dev1' ? 1 : 0)
    await expect(actions.getByRole('button', { name: 'Gửi duyệt', exact: true })).toHaveCount(0)
    await expect(actions.getByRole('link', { name: 'Chuẩn bị triển khai', exact: true })).toHaveCount(0)
    if (username === 'appr1' || username === 'dev1') {
      const buttonsBox = await actions.boundingBox()
      const informationBox = await summary.getByText(request.reason, { exact: true }).boundingBox()
      expect(buttonsBox!.y).toBeGreaterThan(informationBox!.y + informationBox!.height)
    }
    await context.grantPermissions(['clipboard-read', 'clipboard-write'])
    await summary.getByRole('button', { name: 'Sao chép mã yêu cầu', exact: true }).click()
    expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(request.id)
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
    if (username === 'appr1') await page.screenshot({ path: `test-results/request-overview-${width}.png`, fullPage: true })
  })
}
