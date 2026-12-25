import { fileURLToPath } from 'node:url'
import { signOut } from './sign-out'
import { expect, test, type Page } from '@playwright/test'

async function login(page: Page, username: string) {
  await page.goto('/')
  await page.getByLabel('Tên đăng nhập').fill(username)
  await page.getByLabel('Mật khẩu').fill('releasepass-demo')
  const response = page.waitForResponse((entry) => entry.url().endsWith('/api/auth/login') && entry.ok())
  await page.getByRole('button', { name: 'Đăng nhập' }).click()
  await expect(page.getByRole('heading', { name: /^(Tổng quan|Yêu cầu phát hành|Hàng chờ duyệt)$/ })).toBeVisible()
  return (await (await response).json() as { token: string }).token
}

function nav(page: Page, name: string) {
  return page.getByRole('navigation', { name: 'Điều hướng chính' }).getByRole('link', { name, exact: true })
}

test('blocks every Phase 5 route and admin API for a non-admin', async ({ page }) => {
  const token = await login(page, 'dev1')
  for (const path of ['/admin/users', '/admin/projects', '/admin/environments', '/admin/cards', '/admin/audit']) {
    await page.evaluate((url) => {
      history.pushState(null, '', url)
      dispatchEvent(new PopStateEvent('popstate'))
    }, path)
    await expect(page.getByRole('heading', { name: '403 — Không có quyền truy cập' })).toBeVisible()
  }
  const status = await page.evaluate(async (value) => Promise.all(['/api/users', '/api/runners', '/api/audit-events'].map(async (path) =>
    (await fetch(path, { headers: { Authorization: 'Bearer ' + value } })).status)), token)
  expect(status).toEqual([403, 403, 403])
})

test('creates an account, assigns Approver in P2 and checks the new account menu', async ({ page }) => {
  const username = 'phase5-user'
  const password = 'example-admin-test-password'
  await login(page, 'admin')
  await nav(page, 'Người dùng').click()
  await page.getByRole('table', { name: 'Danh sách tài khoản' }).getByRole('link', { name: 'admin', exact: true }).click()
  await expect(page.getByRole('button', { name: 'Vô hiệu hóa' })).toHaveCount(0)
  await page.getByRole('link', { name: 'Về danh sách người dùng' }).click()
  await page.getByRole('button', { name: 'Tạo tài khoản', exact: true }).click()
  const dialog = page.getByRole('dialog', { name: 'Tạo tài khoản' })
  const create = dialog.getByRole('form', { name: 'Tạo tài khoản' })
  await create.getByLabel('Tên đăng nhập').fill(username)
  await create.getByLabel('Mật khẩu', { exact: true }).fill(password)
  await create.getByLabel('Nhập lại mật khẩu', { exact: true }).fill(password)
  await create.getByRole('button', { name: 'Tạo tài khoản' }).click()
  await dialog.getByRole('link', { name: 'Xem tài khoản' }).click()

  await expect(page.getByRole('form', { name: 'Gán vai trò' })).toHaveCount(0)
  await nav(page, 'Dự án').click()
  await page.getByRole('link', { name: 'P2-Other', exact: true }).click()
  await page.getByRole('tab', { name: 'Thành viên', exact: true }).click()
  await page.getByRole('button', { name: 'Gán vai trò', exact: true }).click()
  const grant = page.getByRole('form', { name: 'Gán vai trò' })
  await grant.getByLabel('Tài khoản', { exact: true }).selectOption({ label: username })
  await grant.getByLabel('Vai trò').selectOption('APPROVER')
  await grant.getByRole('button', { name: 'Gán vai trò' }).click()
  await expect(grant.getByRole('status')).toContainText('P2-Other')
  await grant.getByRole('button', { name: 'Xác nhận', exact: true }).click()
  await expect(page.getByRole('region', { name: 'Danh sách thành viên' })).toContainText(username)
  await nav(page, 'Người dùng').click()
  await page.getByRole('link', { name: username, exact: true }).click()
  await expect(page.getByRole('region', { name: 'Vai trò theo dự án' })).toContainText('APPROVER')
  await page.getByRole('link', { name: 'Về danh sách người dùng' }).click()
  async function changeState(label: string, confirm: string) {
    await page.getByRole('button', { name: `Thao tác cho ${username}`, exact: true }).click()
    await page.getByRole('menuitem', { name: label, exact: true }).click()
    const dialog = page.getByRole('dialog')
    await dialog.getByRole('button', { name: confirm, exact: true }).click()
    await expect(dialog).toBeHidden()
  }
  await changeState('Vô hiệu hóa', 'Xác nhận vô hiệu hóa')
  const row = page.getByRole('row').filter({ has: page.getByRole('link', { name: username, exact: true }) })
  await expect(row.locator('[data-status="DISABLED"]')).toHaveAttribute('data-tone', 'neutral')
  await changeState('Kích hoạt', 'Xác nhận kích hoạt')
  await expect(row.locator('[data-status="ACTIVE"]')).toHaveAttribute('data-tone', 'success')

  await signOut(page)
  await page.getByLabel('Tên đăng nhập').fill(username)
  await page.getByLabel('Mật khẩu').fill(password)
  await page.getByRole('button', { name: 'Đăng nhập' }).click()
  await expect(page.getByRole('combobox', { name: 'Dự án', exact: true }).locator('option:checked')).toHaveText(/P2-Other/)
  await expect(nav(page, 'Chờ duyệt')).toBeVisible()
  await expect(nav(page, 'Hạn mức ký')).toHaveCount(0)
  await expect(nav(page, 'Người dùng')).toHaveCount(0)
  await expect(nav(page, 'Kho APK')).toHaveCount(0)
})

test('quota administration is absent and its old URL redirects to cards', async ({ page }) => {
  await login(page, 'admin')
  await expect(nav(page, 'Cấp hạn mức')).toHaveCount(0)
  await page.goto('/admin/quota-grants')
  await expect(page).toHaveURL(/\/admin\/cards$/)
  await expect(page.getByRole('form', { name: 'Tạo khoản cấp' })).toHaveCount(0)
})

test('registers and binds a runner, removes the token on close, and validates device serial', async ({ page }) => {
  const access = await login(page, 'admin')
  await nav(page, 'Dự án').click()
  await page.getByRole('link', { name: 'P1-Demo', exact: true }).click()
  await page.getByRole('tab', { name: 'Chính sách APK' }).click()
  const policy = page.getByRole('form', { name: 'Chính sách APK' })
  await policy.getByLabel('Package name').fill('com.releasepass.phase5')
  const savePolicy = page.waitForResponse((entry) => entry.url().endsWith('/apk-policy') && entry.request().method() === 'PUT')
  await policy.getByRole('button', { name: 'Lưu chính sách' }).click()
  expect((await savePolicy).ok()).toBe(true)
  await expect(policy.getByLabel('Package name')).toHaveValue('com.releasepass.phase5')

  await page.evaluate(() => { history.pushState({}, '', '/admin/environments'); window.dispatchEvent(new PopStateEvent('popstate')) })
  const environment = page.getByRole('form', { name: 'Thêm môi trường' })
  await environment.getByLabel('Tên môi trường').fill('release-test')
  await environment.getByRole('button', { name: 'Thêm môi trường' }).click()
  await expect(page.getByLabel('Môi trường quản trị').locator('option:checked')).toHaveText('release-test')
  const device = page.getByRole('form', { name: 'Thêm thiết bị' })
  await device.getByLabel('Tên thiết bị').fill('Thiết bị thử')
  await device.getByLabel('Serial').fill('physical-123')
  expect(await device.getByLabel('Serial').evaluate((input: HTMLInputElement) => input.validity.patternMismatch)).toBe(true)
  await device.getByLabel('Serial').fill('emulator-5558')
  await device.getByRole('button', { name: 'Thêm thiết bị' }).click()
  const binding = page.getByRole('form', { name: 'Gán runner cho Thiết bị thử' })
  await expect(binding).toBeVisible()

  const runner = page.getByRole('form', { name: 'Đăng ký runner' })
  await runner.getByLabel('Tên runner').fill('Phase 5 Runner')
  const response = page.waitForResponse((entry) => entry.url().endsWith('/api/runners') && entry.request().method() === 'POST')
  await runner.getByRole('button', { name: 'Đăng ký runner' }).click()
  const { token, id } = await (await response).json() as { token: string; id: string }
  const dialog = page.getByRole('dialog', { name: 'Token runner' })
  await expect(dialog.getByRole('button', { name: 'Sao chép token runner' })).toBeVisible()
  await expect(dialog.locator('code').filter({ hasText: token })).toHaveCount(1)
  await dialog.getByRole('button', { name: 'Đóng' }).click()
  await expect(dialog).toHaveCount(0)
  await expect(page.locator('code').filter({ hasText: token })).toHaveCount(0)

  await binding.getByLabel('Runner').selectOption({ label: 'Phase 5 Runner' })
  const bound = page.waitForResponse((entry) => entry.url().endsWith('/runner') && entry.request().method() === 'POST')
  await binding.getByRole('button', { name: 'Gán runner' }).click()
  expect(await (await bound).json()).toMatchObject({ runner_id: id })
  const safe = await page.evaluate(async ({ access, token }) => {
    const headers = { Authorization: 'Bearer ' + access }
    const bodies = await Promise.all(['/api/runners', '/api/audit-events'].map(async (path) => (await fetch(path, { headers })).text()))
    return bodies.every((body) => !body.includes(token))
  }, { access, token })
  expect(safe).toBe(true)
})

test('edits card policy, revokes online, and filters the audit record', async ({ page }) => {
  await login(page, 'admin')
  await nav(page, 'Quản lý thẻ').click()
  await page.getByRole('button', { name: /Xem chi tiết/ }).first().click()
  const card = page.getByRole('region', { name: 'Chi tiết thẻ' })
  await card.getByRole('tab', { name: 'Chính sách' }).click()
  await expect(card.getByRole('region', { name: 'Public key theo phiên bản' })).toBeVisible()
  const pin = card.getByRole('form', { name: 'Chu kỳ PIN' })
  await pin.getByLabel('Số ngày hiệu lực PIN').fill('366')
  expect(await pin.getByLabel('Số ngày hiệu lực PIN').evaluate((input: HTMLInputElement) => input.validity.rangeOverflow)).toBe(true)
  await pin.getByLabel('Số ngày hiệu lực PIN').fill('90')
  const policy = page.waitForResponse((entry) => entry.url().endsWith('/pin-policy'))
  await pin.getByRole('button', { name: 'Lưu chu kỳ PIN' }).click()
  expect(await (await policy).json()).toMatchObject({ pin_validity_days: 90 })

  await card.getByRole('button', { name: 'Thu hồi thẻ' }).click()
  const revoke = page.getByRole('dialog', { name: 'Thu hồi thẻ' })
  await revoke.getByRole('button', { name: 'Xác nhận thu hồi' }).click()
  await expect(revoke.getByText('Nhập lý do.')).toBeVisible()
  await revoke.getByLabel('Lý do').fill('Thu hồi thẻ thử nghiệm')
  const response = page.waitForResponse((entry) => entry.url().endsWith('/revoke') && entry.ok())
  await revoke.getByRole('button', { name: 'Xác nhận thu hồi' }).click()
  const trace = (await response).headers()['x-correlation-id']
  await expect(card.getByRole('region', { name: 'Trạng thái thu hồi', exact: true }).getByText('Đã thu hồi', { exact: true })).toBeVisible()
  await expect(card.getByText('Chưa xác nhận', { exact: true })).toBeVisible()
  await expect(card.getByText('Trên thẻ', { exact: true })).toBeVisible()
  await expect(card.getByRole('button', { name: 'Thu hồi thẻ', exact: true })).toHaveCount(0)
  await card.getByRole('tab', { name: 'Chính sách', exact: true }).click()
  await expect(card.getByLabel('Số ngày hiệu lực PIN', { exact: true })).toBeDisabled()
  await expect(card.getByLabel('Số ngày hiệu lực khóa', { exact: true })).toBeDisabled()

  await card.getByRole('link', { name: 'Quản lý thẻ', exact: true }).click()
  await nav(page, 'Audit').click()
  await page.getByRole('radio', { name: 'Thẻ', exact: true }).click()
  await page.getByLabel('Tìm kiếm').fill(trace)
  const audit = page.getByRole('region', { name: 'Sự kiện audit' })
  await expect(audit.getByText('Thu hồi thẻ')).toBeVisible()
  await expect(audit.getByText('card.revoke')).toBeVisible()
  await expect(audit.getByRole('row')).toHaveCount(2)
  await audit.getByRole('button', { name: /Xem chi tiết sự kiện/ }).click()
  const detail = page.getByRole('dialog', { name: /Sự kiện #/ })
  await expect(detail.getByText(trace)).toBeVisible()
  await detail.getByRole('button', { name: 'Đóng' }).click()
  await page.getByRole('radio', { name: 'Tài khoản', exact: true }).click()
  await expect(page.getByText('Không có sự kiện phù hợp.')).toBeVisible()
  await page.getByRole('button', { name: 'Xóa bộ lọc' }).click()
  await page.getByLabel('Từ ngày').fill('2099-01-01')
  await expect(page.getByText('Không có sự kiện phù hợp.')).toBeVisible()
})

test('admin fills the APK policy from a signed APK, then saves it', async ({ page }) => {
  await login(page, 'admin')
  await nav(page, 'Dự án').click()
  await page.getByRole('link', { name: 'P1-Demo', exact: true }).click()
  await page.getByRole('tab', { name: 'Chính sách APK' }).click()
  const policy = page.getByRole('form', { name: 'Chính sách APK' })
  await policy.getByLabel('Package name').fill('com.example.temporary')
  const picker = page.getByLabel('Tệp APK để lấy chính sách')
  await picker.setInputFiles({ name: 'notes.txt', mimeType: 'text/plain', buffer: Buffer.from('x') })
  await expect(page.getByRole('alert')).toContainText('.apk')
  await picker.setInputFiles({ name: 'broken.apk', mimeType: 'application/vnd.android.package-archive', buffer: Buffer.from('not a zip') })
  await expect(page.getByText('Không đọc được APK. Chọn APK hoàn chỉnh, đã ký bằng một chứng chỉ.')).toBeVisible()
  const apk = fileURLToPath(new URL('../../backend/tests/fixtures/apk/app-v1.apk', import.meta.url))
  await picker.setInputFiles(apk)
  await expect(page.getByRole('status').filter({ hasText: 'Đã điền từ app-v1.apk' })).toBeVisible()
  await expect(policy.getByLabel('Package name')).not.toHaveValue('com.example.temporary')
  await expect(policy.getByLabel('SHA-256 chứng chỉ')).toHaveValue(/^[0-9a-f]{64}$/)
  const metadata = { package_name: await policy.getByLabel('Package name').inputValue(),
    certificate_sha256: await policy.getByLabel('SHA-256 chứng chỉ').inputValue() }
  const save = page.waitForResponse((entry) => entry.url().endsWith('/apk-policy') && entry.request().method() === 'PUT')
  await policy.getByRole('button', { name: 'Lưu chính sách' }).click()
  const request = (await save).request().postDataJSON() as { package_name: string; certificate_sha256: string }
  expect(request).toMatchObject(metadata)
  expect((await save).ok()).toBe(true)
})

test('admin checks audit log integrity and anchors the chain head', async ({ page }) => {
  await login(page, 'admin')
  await page.goto('/admin/audit')
  const panel = page.getByRole('region', { name: 'Toàn vẹn nhật ký' })
  await expect(panel.getByRole('status')).toHaveText('Chưa kiểm tra trong phiên này.')
  await panel.getByRole('button', { name: 'Kiểm tra', exact: true }).click()
  // A clean check anchors the chain head straight away.
  await expect(panel.getByRole('status')).toContainText('Nguyên vẹn')
  await expect(panel.getByRole('status')).toContainText('1 điểm neo')
  await panel.getByRole('button', { name: 'Kiểm tra lại' }).click()
  await expect(panel.getByRole('status')).toContainText('2 điểm neo')
  await page.screenshot({ path: 'D:/DevTools/Temp/claude/s/212096342531/scratchpad/audit-integrity.png' })
})
