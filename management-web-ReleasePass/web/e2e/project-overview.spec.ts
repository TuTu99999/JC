import { expect, test } from '@playwright/test'

for (const width of [1440, 390]) test(`project overview uses scoped live data and handles an empty project at ${width}px`, async ({ page }) => {
  await page.setViewportSize({ width, height: 1000 })
  await page.goto('/login')
  await page.getByLabel('Tên đăng nhập').fill('admin')
  await page.getByLabel('Mật khẩu', { exact: true }).fill('releasepass-demo')
  const login = page.waitForResponse((response) => response.url().endsWith('/api/auth/login') && response.ok())
  await page.getByRole('button', { name: 'Đăng nhập', exact: true }).click()
  const { token } = await (await login).json() as { token: string }
  const expected = await page.evaluate(async (token) => {
    const get = async (path: string) => {
      const response = await fetch('/api' + path, { headers: { Authorization: 'Bearer ' + token } })
      if (!response.ok) throw new Error('Fixture read failed')
      return response.json()
    }
    const project = '00000000-0000-4000-8000-000000000101'
    const members: { id: string; roles: string[] }[] = await get(`/projects/${project}/members`)
    const history = await get(`/projects/${project}/history`)
    const current = await get('/devices/00000000-0000-4000-8000-000000000301/deployments')
    const installed = current.jobs.find((job: { id: string }) => job.id === current.current_deployment_id)
    const request = history.requests.find((request: { id: string }) => request.id === installed.request_id)
    const artifact = await get(`/artifacts/${request.artifact_id}`)
    return { members: new Set(members.map((member) => member.id)).size,
      developers: members.filter((member) => member.roles.includes('DEVELOPER')).length,
      approvers: members.filter((member) => member.roles.includes('APPROVER')).length,
      pending: history.requests.filter((request: { status: string }) => ['PENDING_APPROVAL', 'PARTIALLY_APPROVED'].includes(request.status)).length,
      version: artifact.version_name, current: current.current_deployment_id }
  }, token)
  async function openProject(name: string) {
    if (width < 768) await page.getByRole('button', { name: 'Mở điều hướng', exact: true }).click()
    await page.getByRole('navigation', { name: 'Điều hướng chính' }).getByRole('link', { name: 'Dự án', exact: true }).click()
    await page.getByRole('link', { name, exact: true }).click()
    await expect(page.getByRole('tab', { name: 'Tổng quan', exact: true })).toHaveAttribute('aria-selected', 'true')
  }
  await openProject('P1-Demo')
  const members = page.getByRole('article', { name: 'Thành viên', exact: true })
  await expect(members.getByText(String(expected.members), { exact: true })).toBeVisible()
  await expect(members.getByText(`${expected.developers} Developer · ${expected.approvers} Approver`, { exact: true })).toBeVisible()
  const installed = page.getByRole('article', { name: 'Bản đang cài', exact: true })
  await expect(installed.getByText(expected.version, { exact: true })).toBeVisible()
  await expect(page.getByRole('article', { name: 'Chờ duyệt', exact: true }).getByText(String(expected.pending), { exact: true })).toBeVisible()
  await expect(page.getByRole('region', { name: 'Thông tin dự án', exact: true })).toContainText('P1-Demo')
  const latest = page.getByRole('region', { name: 'Bản phát hành gần nhất', exact: true })
  await expect(latest.locator('[data-status="SUCCEEDED"]')).toBeVisible()
  await expect(page.getByRole('region', { name: 'Hoạt động gần đây của dự án', exact: true }).getByRole('listitem')).toHaveCount(2)
  await expect(page.getByRole('main').getByRole('form')).toHaveCount(0)
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
  await latest.getByRole('link', { name: 'Xem triển khai', exact: true }).click()
  await expect(page).toHaveURL(new RegExp(`/deployments/${expected.current}\\?project=`))
  await openProject('P2-Other')
  await expect(page.getByRole('article', { name: 'Chờ duyệt', exact: true }).getByText('0', { exact: true })).toBeVisible()
  await expect(page.getByRole('article', { name: 'Bản đang cài', exact: true })).toContainText('Chưa triển khai')
  await expect(page.getByRole('region', { name: 'Bản phát hành gần nhất', exact: true })).toContainText('Chưa có lượt triển khai.')
  await expect(page.getByRole('region', { name: 'Hoạt động gần đây của dự án', exact: true })).toContainText('Chưa có hoạt động.')
  await expect(page.getByRole('link', { name: 'Xem triển khai', exact: true })).toHaveCount(0)
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
})
