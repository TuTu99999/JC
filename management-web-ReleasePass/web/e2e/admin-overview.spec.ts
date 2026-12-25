import { expect, test, type Page } from '@playwright/test'
import type { AdminOverview } from '../src/types/admin'

async function openOverview(page: Page) {
  await page.goto('/')
  await page.getByLabel('Tên đăng nhập').fill('admin')
  await page.getByLabel('Mật khẩu').fill('releasepass-demo')
  const response = page.waitForResponse((item) => new URL(item.url()).pathname === '/api/admin/overview' && item.ok())
  await page.getByRole('button', { name: 'Đăng nhập', exact: true }).click()
  await expect(page.getByRole('region', { name: 'Số liệu hệ thống' })).toBeVisible()
  return await (await response).json() as AdminOverview
}

test('Admin overview renders API numbers above work and every summary action opens its destination', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 })
  const data = await openOverview(page)
  const figures = page.getByRole('region', { name: 'Số liệu hệ thống' })
  const work = page.getByRole('region', { name: 'Việc cần xử lý' })
  const figuresBox = await figures.boundingBox()
  const workBox = await work.boundingBox()
  expect(figuresBox!.y + figuresBox!.height).toBeLessThan(workBox!.y)
  const entries = [
    { label: 'Tài khoản', value: data.users, path: '/admin/users', heading: 'Người dùng' },
    { label: 'Dự án', value: data.projects, path: '/admin/projects', heading: 'Dự án' },
    { label: 'Thẻ hoạt động', value: data.active_cards, path: '/admin/cards', heading: 'Quản lý thẻ' },
    { label: 'Thẻ cần kiểm tra', value: data.warning_cards, path: '/admin/cards', heading: 'Quản lý thẻ' },
  ]
  for (const entry of entries) {
    const metric = figures.getByRole('link', { name: new RegExp(entry.label) })
    await expect(metric.getByText(String(entry.value), { exact: true })).toBeVisible()
    await metric.click()
    await expect(page).toHaveURL(new RegExp(`${entry.path}$`))
    await expect(page.getByRole('heading', { name: entry.heading, exact: true })).toBeVisible()
    await page.getByRole('navigation').getByRole('link', { name: 'Tổng quan', exact: true }).click()
  }
  for (const label of ['Xem thẻ · PIN sắp hoặc đã hết hạn', 'Xem thẻ · Khóa ký cần kiểm tra']) {
    await work.getByRole('link', { name: label, exact: true }).click()
    await expect(page.getByRole('table', { name: 'Danh sách thẻ' })).toBeVisible()
    await page.getByRole('navigation').getByRole('link', { name: 'Tổng quan', exact: true }).click()
  }
  const recent = page.getByRole('region', { name: 'Thẻ cấp gần đây' })
  const activity = page.getByRole('region', { name: 'Hoạt động gần đây' })
  const [left, right] = await Promise.all([recent.boundingBox(), activity.boundingBox()])
  expect(Math.abs(left!.y - right!.y)).toBeLessThan(1)
  expect(Math.abs(left!.height - right!.height)).toBeLessThan(1)
  await recent.getByRole('link', { name: 'Xem tất cả' }).click()
  await expect(page.getByRole('table', { name: 'Danh sách thẻ' })).toBeVisible()
  await page.getByRole('navigation').getByRole('link', { name: 'Tổng quan', exact: true }).click()
  await activity.getByRole('link', { name: 'Xem nhật ký' }).click()
  await expect(page).toHaveURL(/\/admin\/audit$/)
})

test('Admin overview stacks cleanly on mobile without horizontal overflow', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await openOverview(page)
  const work = await page.getByRole('region', { name: 'Việc cần xử lý' }).boundingBox()
  const recent = await page.getByRole('region', { name: 'Thẻ cấp gần đây' }).boundingBox()
  const activity = await page.getByRole('region', { name: 'Hoạt động gần đây' }).boundingBox()
  expect(work!.y + work!.height).toBeLessThan(recent!.y)
  expect(recent!.y + recent!.height).toBeLessThan(activity!.y)
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBe(true)
})
