import { signOut } from './sign-out'
import { expect, test, type Page } from '@playwright/test'

async function login(page: Page, username: string, password = 'releasepass-demo') {
  await page.getByLabel('Tên đăng nhập').fill(username)
  await page.getByLabel('Mật khẩu').fill(password)
  await page.getByRole('button', { name: 'Đăng nhập' }).click()
}

const users = [
  { name: 'admin', admin: true, approver: false, allProjects: true },
  { name: 'dev1', admin: false, approver: false, allProjects: false },
  { name: 'appr1', admin: false, approver: true, allProjects: false },
  { name: 'appr2', admin: false, approver: true, allProjects: false },
  { name: 'dev_appr', admin: false, approver: true, allProjects: false },
  { name: 'multi1', admin: false, approver: true, allProjects: true },
  { name: 'admin_appr', admin: true, approver: true, allProjects: true },
]
const forbidden = '403 — Không có quyền truy cập'

test('starts in mock mode and intercepts the health request', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByRole('heading', { name: 'Đăng nhập' })).toBeVisible()
  const health = await page.evaluate(async () => {
    const response = await fetch('/api/health')
    return { status: response.status, body: await response.json(), id: response.headers.get('X-Correlation-ID') }
  })
  expect(health).toMatchObject({ status: 200, body: { status: 'ok' }, id: expect.any(String) })
})

for (const user of users) {
  test(`${user.name} sees authorized navigation and retains session and route on reload`, async ({ page }) => {
    await page.goto('/')
    const loginResponse = page.waitForResponse((response) => response.url().endsWith('/api/auth/login') && response.ok())
    await login(page, user.name)
    await expect(page.getByRole('heading', { name: /^(Tổng quan|Yêu cầu phát hành|Hàng chờ duyệt)$/ })).toBeVisible()
    const nav = page.getByRole('navigation', { name: 'Điều hướng chính' })
    await expect(nav.getByRole('link', { name: 'Tổng quan', exact: true })).toHaveCount(user.admin ? 1 : 0)
    const links = await nav.getByRole('link').evaluateAll((items) => items.map((item) => item.getAttribute('href')))
    expect(new Set(links).size).toBe(links.length)
    const { token } = await (await loginResponse).json() as { token: string }
    expect(await page.evaluate((secret) => {
      const contains = (storage: Storage) => Object.entries(storage).some(([key, value]) =>
        key.includes(secret) || value.includes(secret))
      return contains(localStorage) || contains(sessionStorage) || decodeURIComponent(location.href).includes(secret)
    }, token)).toBe(false)
    await expect(nav.getByRole('link', { name: 'Người dùng' })).toHaveCount(user.admin ? 1 : 0)
    await expect(nav.getByRole('link', { name: 'Chờ duyệt' })).toHaveCount(user.approver ? 1 : 0)
    await expect(page.getByLabel('Dự án', { exact: true }).locator('option')).toHaveCount(user.admin ? 0 : user.allProjects ? 2 : 1)

    await page.evaluate(() => history.pushState(null, '', '/admin/users'))
    await page.evaluate(() => dispatchEvent(new PopStateEvent('popstate')))
    await expect(page.getByRole('heading', { name: user.admin ? 'Người dùng' : forbidden })).toBeVisible()

    await page.evaluate(() => {
      history.pushState(null, '', '/approvals/inbox')
      dispatchEvent(new PopStateEvent('popstate'))
    })
    await expect(page.getByRole('heading', { name: user.approver ? 'Hàng chờ duyệt' : forbidden })).toBeVisible()

    await page.reload()
    await expect(page).toHaveURL(/\/approvals\/inbox$/)
    await expect(page.getByRole('heading', { name: user.approver ? 'Hàng chờ duyệt' : forbidden })).toBeVisible()
    expect(await page.evaluate(() => document.cookie)).not.toContain('releasepass_mock_session')
    await signOut(page)
    await expect(page).toHaveURL(/\/login$/)
    await page.reload()
    await expect(page.getByRole('heading', { name: 'Đăng nhập' })).toBeVisible()
  })
}

test('switches project and applies the selected project membership', async ({ page }) => {
  await page.goto('/')
  await login(page, 'appr1')
  await expect(page.getByRole('heading', { name: 'Hàng chờ duyệt', exact: true })).toBeVisible()
  await expect(page.getByRole('navigation').getByRole('link', { name: 'Tổng quan', exact: true })).toHaveCount(0)
  await signOut(page)
  await expect(page).toHaveURL(/\/login$/)

  await login(page, 'multi1')
  await page.getByRole('navigation').getByRole('link', { name: 'Kho APK', exact: true }).click()
  await expect(page.getByRole('main').getByRole('button', { name: 'Tải APK', exact: true })).toBeVisible()
  await page.getByRole('combobox', { name: 'Dự án', exact: true }).selectOption('00000000-0000-4000-8000-000000000102')
  await expect(page).toHaveURL(/\/projects\/00000000-0000-4000-8000-000000000102\/artifacts$/)
  await expect(page.getByRole('main').getByRole('button', { name: 'Tải APK', exact: true })).toHaveCount(0)
  await expect(page.getByRole('navigation').getByRole('link', { name: 'Triển khai', exact: true })).toBeVisible()
})

test('blocks repeated login and displays correlation ID with a countdown', async ({ page }) => {
  await page.goto('/')
  for (let i = 0; i < 5; i++) {
    const response = page.waitForResponse((item) => item.url().endsWith('/api/auth/login'))
    await login(page, 'dev1', 'incorrect')
    expect((await response).status()).toBe(401)
    await expect(page.getByRole('button', { name: 'Đăng nhập' })).toBeEnabled()
  }
  await login(page, 'dev1')
  await expect(page.getByRole('timer')).toContainText('Thử lại sau')
  await expect(page.getByRole('button', { name: 'Đăng nhập' })).toBeDisabled()
  await page.getByRole('alert').getByText('Chi tiết lỗi').click()
  await expect(page.getByRole('alert').getByText('Mã tra cứu')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Sao chép mã tra cứu' })).toBeVisible()
})

test('returns to login with a trace when the active session is revoked', async ({ page }) => {
  await page.goto('/')
  const response = page.waitForResponse((item) => item.url().endsWith('/api/auth/login') && item.ok())
  await login(page, 'dev1')
  const { token } = await (await response).json() as { token: string }
  await expect(page.getByRole('heading', { name: /^(Tổng quan|Yêu cầu phát hành|Hàng chờ duyệt)$/ })).toBeVisible()
  const logoutStatus = await page.evaluate(async (sessionToken) => {
    const result = await fetch('/api/auth/logout', { method: 'POST', headers: { Authorization: 'Bearer ' + sessionToken } })
    return result.status
  }, token)
  expect(logoutStatus).toBe(204)
  await page.evaluate(() => {
    history.pushState(null, '', '/requests/00000000-0000-4000-8000-000000000501')
    dispatchEvent(new PopStateEvent('popstate'))
  })
  await expect(page).toHaveURL(/\/login$/)
  await expect(page.getByText('Phiên đã hết hạn. Đăng nhập lại để tiếp tục.', { exact: true })).toBeVisible()
  await page.getByRole('alert').getByText('Chi tiết lỗi').click()
  await expect(page.getByRole('alert').getByText('Mã tra cứu')).toBeVisible()
})
