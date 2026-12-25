import { expect, test } from '@playwright/test'

for (const width of [1536, 1280, 390]) {
  test(`request evidence stays focused and keeps activity only in its journal at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 960 })
    await page.goto('/login')
    await page.getByLabel('Tên đăng nhập').fill('dev1')
    await page.getByLabel('Mật khẩu', { exact: true }).fill('releasepass-demo')
    await page.getByRole('button', { name: 'Đăng nhập' }).click()
    await expect(page.getByRole('heading', { name: 'Yêu cầu phát hành', exact: true })).toBeVisible()
    await page.getByRole('link', { name: 'Bản phát hành staging', exact: true }).click()
    await expect(page.getByRole('heading', { name: 'Chi tiết yêu cầu', exact: true })).toBeVisible()
    await expect(page.getByRole('list', { name: 'Tiến trình yêu cầu' })).toHaveCount(0)
    await expect(page.getByText(/^Người tạo ·/)).toHaveCount(0)
    await expect(page.getByRole('heading', { name: 'Hoạt động mới nhất' })).toHaveCount(0)

    for (const tab of ['So sánh APK', 'Bằng chứng']) {
      await page.getByRole('navigation', { name: 'Các mục yêu cầu' }).getByRole('link', { name: tab, exact: true }).click()
      const compare = tab === 'So sánh APK'
      const title = compare ? 'So sánh APK' : 'Kiểm chứng'
      const region = page.getByRole('region', { name: title, exact: true })
      const content = region.getByRole('region', { name: compare ? 'Bản đang cài' : 'Kết quả kiểm chứng', exact: true })
      const refresh = region.getByRole('button', { name: compare ? 'Tải lại so sánh' : 'Tải lại kiểm chứng', exact: true })
      await expect(content).toBeVisible()
      await expect(page.getByRole('heading', { name: 'Hoạt động mới nhất' })).toHaveCount(0)
      await expect(page.getByText('Chi tiết kỹ thuật', { exact: true })).toHaveCount(0)
      const contentBox = await content.boundingBox()
      expect(contentBox).not.toBeNull()
      if (compare && width >= 900) {
        const proposed = await region.getByRole('region', { name: 'Bản đề nghị', exact: true }).boundingBox()
        expect(Math.abs(proposed!.y - contentBox!.y)).toBeLessThan(2)
        expect(Math.abs(proposed!.height - contentBox!.height)).toBeLessThan(2)
      }
      await refresh.click()
      await expect(refresh).toBeEnabled()
      await expect(content).toBeVisible()
      const size = await page.evaluate(() => ({ document: document.documentElement.scrollWidth, viewport: innerWidth }))
      expect(size.document).toBeLessThanOrEqual(size.viewport)
      if (width === 1536) await page.screenshot({ path: `test-results/request-${compare ? 'comparison' : 'verification'}.png`, fullPage: true })
    }
    await page.getByRole('navigation', { name: 'Các mục yêu cầu' }).getByRole('link', { name: 'Nhật ký yêu cầu', exact: true }).click()
    await expect(page.getByRole('heading', { name: 'Nhật ký yêu cầu', exact: true })).toBeVisible()
    await expect(page.getByText('Tạo yêu cầu', { exact: true })).toBeVisible()
  })
}
