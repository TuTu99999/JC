import { expect, test } from '@playwright/test'

for (const width of [1440, 768, 390]) for (const username of ['admin', 'dev1', 'appr1']) {
  test(`${username} signs out from the sidebar footer at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 })
    await page.goto('/login')
    await page.getByLabel('Tên đăng nhập').fill(username)
    await page.getByLabel('Mật khẩu', { exact: true }).fill('releasepass-demo')
    await page.getByRole('button', { name: 'Đăng nhập', exact: true }).click()
    await expect(page.getByRole('navigation', { name: 'Điều hướng chính' })).toBeVisible({ visible: width >= 768 })
    await expect(page.getByRole('banner').locator('summary')).toHaveCount(0)
    if (width < 768) await page.getByRole('button', { name: 'Mở điều hướng' }).click()
    const button = page.getByRole('button', { name: 'Đăng xuất', exact: true })
    await expect(button).toBeVisible()
    await expect(button.locator('svg')).toHaveCount(1)
    await expect(button.locator('svg')).toHaveAttribute('aria-hidden', 'true')
    const bounds = await button.boundingBox()
    expect(bounds!.x).toBeLessThan(width / 2)
    expect(bounds!.y + bounds!.height).toBeLessThanOrEqual(900)
    expect(bounds!.y).toBeGreaterThan(780)
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
    await button.click()
    await expect(page.getByRole('heading', { name: 'Đăng nhập', exact: true })).toBeVisible()
    await page.reload()
    await expect(page.getByRole('heading', { name: 'Đăng nhập', exact: true })).toBeVisible()
  })
}
