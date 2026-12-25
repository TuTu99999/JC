import { expect, test } from '@playwright/test'

for (const width of [1440, 390]) test(`project directory and membership dialogs work at ${width}px`, async ({ page }) => {
  test.setTimeout(120000)
  await page.setViewportSize({ width, height: 1000 })
  await page.goto('/login')
  await page.getByLabel('Tên đăng nhập').fill('admin')
  await page.getByLabel('Mật khẩu', { exact: true }).fill('releasepass-demo')
  const login = page.waitForResponse((response) => response.url().endsWith('/api/auth/login') && response.ok())
  await page.getByRole('button', { name: 'Đăng nhập', exact: true }).click()
  const { token } = await (await login).json() as { token: string }
  await page.evaluate(async (token) => {
    for (let i = 1; i <= 13; i++) {
      const response = await fetch('/api/projects', { method: 'POST', headers: { Authorization: 'Bearer ' + token,
        'Content-Type': 'application/json' }, body: JSON.stringify({ name: 'ui-project-' + String(i).padStart(2, '0') }) })
      if (!response.ok) throw new Error('Could not prepare test projects')
    }
  }, token)
  if (width < 768) await page.getByRole('button', { name: 'Mở điều hướng', exact: true }).click()
  await page.getByRole('navigation', { name: 'Điều hướng chính' }).getByRole('link', { name: 'Dự án', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Dự án', exact: true })).toBeVisible()
  await expect(page.getByRole('tablist', { name: 'Cấu hình dự án' })).toHaveCount(0)
  await expect(page.getByRole('form', { name: 'Tạo dự án' })).toHaveCount(0)
  await page.getByRole('button', { name: 'Tạo dự án', exact: true }).click()
  const create = page.getByRole('dialog', { name: 'Tạo dự án', exact: true })
  await create.getByLabel('Tên dự án', { exact: true }).fill('Cancelled project')
  await create.getByRole('button', { name: 'Hủy', exact: true }).click()
  await expect(create).toBeHidden()
  await page.getByRole('button', { name: 'Tạo dự án', exact: true }).click()
  await expect(create.getByLabel('Tên dự án', { exact: true })).toHaveValue('')
  const box = await create.boundingBox()
  expect(Math.abs(box!.x + box!.width / 2 - width / 2)).toBeLessThan(2)
  await create.getByLabel('Tên dự án', { exact: true }).fill('UI mới')
  const saved = page.waitForResponse((response) => new URL(response.url()).pathname === '/api/projects' && response.request().method() === 'POST' && response.ok())
  await create.getByRole('form', { name: 'Tạo dự án' }).getByRole('button', { name: 'Tạo dự án', exact: true }).click()
  const project = await (await saved).json() as { id: string }
  await expect(create).toBeHidden()
  await expect(page.getByText('Đã tạo dự án UI mới.', { exact: true })).toBeVisible()

  await page.getByLabel('Tìm dự án', { exact: true }).fill('ui-project-')
  const rows = width < 768 ? page.getByRole('list', { name: 'Danh sách dự án' }).locator(':scope > li')
    : page.getByRole('table', { name: 'Danh sách dự án' }).locator('tbody > tr')
  await expect(rows).toHaveCount(10)
  const projectsPager = page.getByRole('navigation', { name: 'Phân trang Danh sách dự án' })
  await projectsPager.getByRole('button', { name: 'Trang sau', exact: true }).click()
  await expect(rows).toHaveCount(3)
  await page.getByLabel('Tìm dự án', { exact: true }).fill('ui-project-13')
  await expect(rows).toHaveCount(1)
  await expect(projectsPager).toHaveCount(0)
  await expect(rows.first().locator('.lucide-chevron-right')).toHaveCount(0)


  // Account 105 lies beyond the first API page; it must still be available to assign.
  await page.evaluate(async ({ token, projectId }) => {
    const headers = { Authorization: 'Bearer ' + token, 'Content-Type': 'application/json' }
    for (let i = 1; i <= 105; i++) {
      const response = await fetch('/api/users', { method: 'POST', headers,
        body: JSON.stringify({ username: 'ui-member-' + String(i).padStart(3, '0'), password: 'releasepass-demo' }) })
      if (!response.ok) throw new Error('Could not prepare test account')
      const user = await response.json() as { id: string }
      if (i <= 11) {
        const assigned = await fetch(`/api/projects/${projectId}/members`, { method: 'POST', headers,
          body: JSON.stringify({ user_id: user.id, role: 'DEVELOPER' }) })
        if (!assigned.ok) throw new Error('Could not prepare test membership')
      }
    }
  }, { token, projectId: project.id })
  await page.getByLabel('Tìm dự án', { exact: true }).fill('UI mới')
  const projectRow = rows.first()
  const rowBounds = await projectRow.boundingBox()
  await projectRow.click({ position: { x: rowBounds!.width - 8, y: rowBounds!.height / 2 } })
  await expect(page.getByRole('heading', { name: 'UI mới', exact: true })).toBeVisible()
  await page.getByRole('navigation', { name: 'Đường dẫn dự án' }).getByRole('link', { name: 'Dự án', exact: true }).click()
  await page.getByLabel('Tìm dự án', { exact: true }).fill('UI mới')
  await page.getByRole('link', { name: 'UI mới', exact: true }).focus()
  await page.keyboard.press('Enter')
  await expect(page.getByRole('heading', { name: 'UI mới', exact: true })).toBeVisible()
  if (width >= 768) await expect(page.getByRole('navigation', { name: 'Điều hướng chính' }).getByRole('link', { name: 'Dự án', exact: true })).toHaveAttribute('aria-current', 'page')
  const overview = page.getByRole('tab', { name: 'Tổng quan', exact: true })
  await expect(overview).toHaveAttribute('aria-selected', 'true')
  await overview.focus()
  await page.keyboard.press('ArrowRight')
  await expect(page.getByRole('tab', { name: 'Thành viên', exact: true })).toBeFocused()
  await expect(page).toHaveURL(/tab=members/)
  await expect(page.getByRole('form', { name: 'Gán vai trò' })).toHaveCount(0)
  await page.getByRole('button', { name: 'Gán vai trò', exact: true }).click()
  const dialog = page.getByRole('dialog', { name: 'Gán vai trò', exact: true })
  const form = dialog.getByRole('form', { name: 'Gán vai trò' })
  await form.getByLabel('Tài khoản', { exact: true }).selectOption({ label: 'ui-member-105' })
  await form.getByLabel('Vai trò', { exact: true }).selectOption('APPROVER')
  await form.getByRole('button', { name: 'Gán vai trò', exact: true }).click()
  await expect(form.getByRole('status')).toContainText('UI mới')
  await form.getByRole('button', { name: 'Xác nhận', exact: true }).click()
  await expect(dialog).toBeHidden()
  const memberRows = width < 768 ? page.getByRole('list', { name: 'Danh sách thành viên' }).locator(':scope > li')
    : page.getByRole('table', { name: 'Danh sách thành viên' }).locator('tbody > tr')
  await expect(memberRows).toHaveCount(10)
  await page.getByRole('navigation', { name: 'Phân trang Danh sách thành viên' }).getByRole('button', { name: 'Trang sau', exact: true }).click()
  await expect(memberRows).toHaveCount(2)
  await page.getByLabel('Tìm tài khoản', { exact: true }).fill('ui-member-105')
  await expect(memberRows).toHaveCount(1)
  await expect(memberRows.first()).toContainText('Approver')
  if (width < 768) expect((await memberRows.first().boundingBox())!.height).toBeLessThan(170)
  await expect(page.getByRole('navigation', { name: 'Phân trang Danh sách thành viên' })).toHaveCount(0)
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
})
