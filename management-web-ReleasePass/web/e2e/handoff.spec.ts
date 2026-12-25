import { signOut } from './sign-out'
import { readFile } from 'node:fs/promises'
import { expect, test, type Page } from '@playwright/test'
import { ensureCardConnection, openAssignedRequest, openSigningFrame, signRequest } from './signing-flow'
import { confirmDeveloperSubmission } from './developer-submit-flow'

async function login(page: Page, username: string) {
  await page.getByLabel('Tên đăng nhập').fill(username)
  await page.getByLabel('Mật khẩu').fill('releasepass-demo')
  await page.getByRole('button', { name: 'Đăng nhập' }).click()
  await expect(page.getByRole('heading', { name: /^(Tổng quan|Yêu cầu phát hành|Hàng chờ duyệt)$/ })).toBeVisible()
}

async function switchAccount(page: Page, username: string) {
  await signOut(page)
  await expect(page).toHaveURL(/\/login$/)
  await login(page, username)
}

function nav(page: Page, name: string) {
  return page.getByRole('navigation', { name: 'Điều hướng chính' }).getByRole('link', { name, exact: true })
}

test('approver signs without grants, prepares and polls the mock runner to success', async ({ page }) => {
  test.setTimeout(60_000)
  const reason = 'Phát hành thử qua app'
  await page.goto('/')
  await login(page, 'dev1')
  await nav(page, 'Yêu cầu phát hành').click()
  await page.getByRole('link', { name: 'Tạo yêu cầu' }).click()
  const draft = page.getByRole('form', { name: 'Tạo yêu cầu phát hành' })
  await draft.getByLabel('Bản APK').selectOption({ label: 'com.releasepass.demo · 1.1.0' })
  await draft.getByRole('button', { name: 'Tiếp tục' }).click()
  await draft.getByLabel('Môi trường').selectOption({ label: 'staging' })
  await draft.getByLabel('Thiết bị').selectOption({ label: 'Android staging · emulator-5554' })
  await draft.getByLabel('Người duyệt').selectOption({ label: 'appr1' })
  await draft.getByRole('button', { name: 'Tiếp tục' }).click()
  await draft.getByLabel('Lý do').fill(reason)
  await draft.getByRole('button', { name: 'Lưu bản nháp' }).click()
  await expect(page.getByRole('heading', { name: 'Chi tiết yêu cầu', exact: true })).toBeVisible()
  await confirmDeveloperSubmission(page)
  await expect(page.getByRole('button', { name: 'Rút yêu cầu', exact: true })).toBeVisible()
  const newRequestPath = new URL(page.url()).pathname

  await switchAccount(page, 'appr2')
  await nav(page, 'Chờ duyệt').click()
  await expect(page.getByText('Chưa có yêu cầu chờ bạn duyệt.')).toBeVisible()
  await page.evaluate((path) => { history.pushState(null, '', path); dispatchEvent(new PopStateEvent('popstate')) }, newRequestPath)
  await expect(page.getByRole('heading', { name: 'Chi tiết yêu cầu' })).toBeVisible()
  await expect(page.getByRole('link', { name: 'Xem và ký duyệt' })).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'Từ chối', exact: true })).toHaveCount(0)

  await switchAccount(page, 'appr1')
  await ensureCardConnection(page)
  await nav(page, 'Chờ duyệt').click()
  await openAssignedRequest(page, reason)
  await signRequest(page)
  await expect(page.getByRole('region', { name: 'Kết quả ký' }).getByText('Chữ ký hợp lệ', { exact: true })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Ký duyệt thành công', exact: true })).toBeVisible()
  await page.getByRole('link', { name: 'Chuẩn bị triển khai' }).click()
  await expect(page.getByLabel('Lượt duyệt còn hiệu lực').locator('option:checked')).toHaveText(reason)

  const prepare = page.getByRole('form', { name: 'Chuẩn bị triển khai' })
  const prepared = page.waitForResponse((response) => response.url().endsWith('/deployments/prepare') && response.ok())
  await prepare.getByRole('button', { name: 'Chuẩn bị' }).click()
  const { id: jobId } = await (await prepared).json() as { id: string }
  await expect(page).toHaveURL(new RegExp('/deployments/' + jobId))
  const detail = page.getByRole('region', { name: 'Chi tiết triển khai' })
  await expect(detail.getByRole('heading', { name: 'Kiểm chứng' })).toBeVisible()
  await detail.getByRole('button', { name: 'Triển khai lên Android staging', exact: true }).click()
  await detail.getByRole('button', { name: 'Xác nhận triển khai lên Android staging (giả lập)' }).click()
  await expect(detail.getByText('Đang triển khai', { exact: true })).toBeVisible({ timeout: 12000 })
  await expect(detail.getByText('Thành công')).toBeVisible({ timeout: 15000 })
  await nav(page, 'Lịch sử').click()
  const fixtureUrl = new URL('../../backend/tests/fixtures/apk/fixtures.json', import.meta.url)
  const fixtures = JSON.parse(await readFile(fixtureUrl, 'utf8')) as { version_name: string; sha256: string }[]
  const sha = fixtures.find(({ version_name }) => version_name === '1.1.0')!.sha256
  await page.getByLabel('Loại hoạt động').selectOption('DEPLOYMENT')
  const timeline = page.getByRole('list', { name: 'Hoạt động phát hành' })
  const requestHistory = timeline.getByRole('listitem').filter({ has: page.getByRole('link', { name: reason, exact: true }) })
  await expect(requestHistory.getByRole('link', { name: 'Xem triển khai' }).first()).toHaveAttribute('href', new RegExp('/deployments/' + jobId))
  await requestHistory.getByRole('link', { name: 'Xem triển khai' }).first().click()
  await expect(page.getByTitle(sha).first()).toBeVisible()
})

test('personal card keeps the connection after a confirmed PIN change', async ({ page }) => {
  test.setTimeout(60000)
  await page.goto('/')
  await login(page, 'appr1')
  await nav(page, 'Chờ duyệt').click()
  await openAssignedRequest(page, 'Bản phát hành staging')
  await signRequest(page)

  await nav(page, 'Thẻ của tôi').click()
  await expect(page.getByRole('tab', { name: 'Biên nhận thẻ', exact: true })).toHaveCount(0)
  await page.getByRole('tab', { name: 'PIN & bảo mật' }).click()
  await page.getByRole('link', { name: /^Đổi PIN/ }).click()
  const pin = page.frameLocator('iframe[src*="/frame/change-pin?"]')
  await expect(pin.getByRole('button', { name: 'Kết nối thẻ', exact: true })).toHaveCount(0)
  await pin.getByRole('button', { name: 'Mô phỏng đổi PIN' }).click()
  await expect(page.getByText('Đã đổi PIN. Thẻ vẫn kết nối; dùng PIN mới cho lần xác thực tiếp theo.')).toBeVisible()
  await page.getByRole('tab', { name: 'Thông tin thẻ', exact: true }).click()
  await expect(page.getByText('Đã nhận diện thẻ của bạn', { exact: true })).toBeVisible()
  await expect(page.locator('iframe[src*="/frame/change-pin?"]')).toHaveCount(0)
})

test('requires a rejection reason and excludes consumed approvals from prepare', async ({ page }) => {
  await page.goto('/')
  await login(page, 'appr1')
  await nav(page, 'Chờ duyệt').click()
  await openAssignedRequest(page, 'Bản phát hành staging')
  await page.getByRole('button', { name: 'Từ chối', exact: true }).click()
  const dialog = page.getByRole('dialog', { name: 'Từ chối yêu cầu' })
  await dialog.getByRole('button', { name: 'Xác nhận từ chối' }).click()
  await expect(dialog.getByText('Nhập lý do.')).toBeVisible()
  await dialog.getByLabel('Lý do').fill('Cần kiểm tra thêm trên staging')
  const rejected = page.waitForResponse((response) => response.url().endsWith('/reject') && response.request().method() === 'POST')
  await dialog.getByRole('button', { name: 'Xác nhận từ chối' }).click()
  expect((await (await rejected).json()).status).toBe('REJECTED')
  await expect(dialog).toBeHidden()
  await expect(page.getByRole('button', { name: 'Từ chối', exact: true })).toHaveCount(0)

  const loginResponse = page.waitForResponse((response) => response.url().endsWith('/api/auth/login') && response.ok())
  await switchAccount(page, 'appr2')
  const { token } = await (await loginResponse).json() as { token: string }
  await nav(page, 'Triển khai').click()
  await expect(page.getByRole('list', { name: 'Chuẩn bị triển khai' })).toContainText('Thiết bị chưa có lượt duyệt còn hiệu lực.')
  const error = await page.evaluate(async (accessToken) => {
    const result = await fetch('/api/deployments/prepare', {
      method: 'POST', headers: {
        Authorization: 'Bearer ' + accessToken, 'Content-Type': 'application/json', 'Idempotency-Key': crypto.randomUUID(),
      },
      body: JSON.stringify({ approval_id: '00000000-0000-4000-8000-000000000802', runner_id: '00000000-0000-4000-8000-000000000401' }),
    })
    return { status: result.status, code: (await result.json()).error.code }
  }, token)
  expect(error).toEqual({ status: 409, code: 'APPROVAL_CONSUMED' })
})

test('admin revokes approval with a reason and can lock a started deployment for reconciliation', async ({ page }) => {
  test.setTimeout(75_000)
  await page.goto('/')
  await login(page, 'appr1')
  await nav(page, 'Chờ duyệt').click()
  await openAssignedRequest(page, 'Bản phát hành staging')
  await signRequest(page)
  await expect(page.getByRole('heading', { name: 'Ký duyệt thành công', exact: true })).toBeVisible({ timeout: 15000 })
  const requestPath = new URL(page.url()).pathname.replace(/\/sign$/, '')

  await switchAccount(page, 'admin')
  await page.evaluate((path) => { history.pushState({}, '', path); window.dispatchEvent(new PopStateEvent('popstate')) }, requestPath)
  await page.getByRole('button', { name: 'Hủy duyệt khẩn cấp' }).click()
  const revoke = page.getByRole('dialog', { name: 'Hủy duyệt khẩn cấp' })
  await revoke.getByRole('button', { name: 'Xác nhận hủy duyệt' }).click()
  await expect(revoke.getByText('Nhập lý do.')).toBeVisible()
  await revoke.getByLabel('Lý do').fill('Cần xác minh lại bản APK')
  const revoked = page.waitForResponse((response) => response.url().endsWith('/emergency-revoke') && response.ok())
  await revoke.getByRole('button', { name: 'Xác nhận hủy duyệt' }).click()
  expect((await (await revoked).json()).status).toBe('REVOKED')
  await expect(revoke).toBeHidden()

  await switchAccount(page, 'dev1')
  await nav(page, 'Yêu cầu phát hành').click()
  await page.getByRole('link', { name: 'Bản phát hành staging' }).click()
  expect((await confirmDeveloperSubmission(page, 'resubmit')).revision).toBe(2)

  await switchAccount(page, 'appr1')
  await nav(page, 'Chờ duyệt').click()
  await openAssignedRequest(page, 'Bản phát hành staging')
  await signRequest(page)
  await expect(page.getByRole('heading', { name: 'Ký duyệt thành công', exact: true })).toBeVisible({ timeout: 15000 })

  await switchAccount(page, 'appr2')
  await nav(page, 'Triển khai').click()
  const prepare = page.getByRole('form', { name: 'Chuẩn bị triển khai' })
  await prepare.getByLabel('Lượt duyệt còn hiệu lực').selectOption({ label: 'Bản phát hành staging' })
  const prepared = page.waitForResponse((response) => response.url().endsWith('/deployments/prepare') && response.ok())
  await prepare.getByRole('button', { name: 'Chuẩn bị' }).click()
  const { id: jobId } = await (await prepared).json() as { id: string }
  await page.getByRole('button', { name: 'Triển khai lên Android staging', exact: true }).click()
  const run = page.waitForResponse((response) => response.url().endsWith('/mock/handoff/run/' + jobId) && response.ok())
  await page.getByRole('button', { name: 'Xác nhận triển khai lên Android staging (giả lập)' }).click()
  await run

  await switchAccount(page, 'admin')
  // This internal route remains available, but no longer has an Admin menu entry.
  await page.evaluate(() => { history.pushState({}, '', '/deployments'); window.dispatchEvent(new PopStateEvent('popstate')) })
  await page.locator(`main a[href^="/deployments/${jobId!}"]`).first().click()
  await page.getByRole('button', { name: 'Đánh dấu không rõ kết quả' }).click()
  const mark = page.getByRole('dialog', { name: 'Đánh dấu không rõ kết quả' })
  await mark.getByLabel('Lý do').fill('Cần đối soát kết quả thiết bị')
  await mark.getByRole('button', { name: 'Xác nhận đánh dấu' }).click()
  const unknown = page.getByRole('alert').filter({ hasText: 'Chưa xác định kết quả' })
  await expect(unknown).toContainText(jobId)
  await unknown.getByRole('button', { name: 'Kiểm tra lại trạng thái' }).click()
  await expect(unknown).toBeVisible()
  await expect(page.getByRole('button', { name: /Triển khai lên|Cài lại|Đánh dấu thành công|Đánh dấu không rõ kết quả/i })).toHaveCount(0)

  await switchAccount(page, 'appr2')
  await nav(page, 'Triển khai').click()
  await expect(page.getByRole('alert').filter({ hasText: 'Thiết bị đang khóa' })).toBeVisible()
  await expect(page.getByRole('form', { name: 'Chuẩn bị triển khai' })).toHaveCount(0)
})

test('expiry closes the bridge and clears the APK review', async ({ page }) => {
  await page.goto('/')
  await login(page, 'appr1')
  await nav(page, 'Chờ duyệt').click()
  await openAssignedRequest(page, 'Bản phát hành staging')
  const challenge = page.waitForResponse((response) => response.url().endsWith('/signing-challenges') && response.ok())
  const frame = await openSigningFrame(page)
  await expect(frame.getByRole('button', { name: 'Mô phỏng xác thực PIN và ký duyệt' })).toBeEnabled()
  const { expires_at } = await (await challenge).json() as { expires_at: number }
  await page.clock.setFixedTime(new Date(expires_at * 1000 + 1))
  await page.evaluate(() => document.dispatchEvent(new Event('visibilitychange')))
  await expect(page.getByText('Phiên ký đã hết hạn. Hãy xem lại APK.')).toBeVisible()
  await expect(page.getByRole('checkbox', { name: 'Tôi đã kiểm tra APK' })).not.toBeChecked()
  await expect(page.getByRole('button', { name: 'Tiếp tục', exact: true })).toBeDisabled()
  await expect(page.getByRole('button', { name: 'Xác nhận và tiếp tục' })).toHaveCount(0)
  await expect(page.locator('iframe[title="Dịch vụ thẻ ReleasePass"]')).toHaveCount(0)
})

test('wrong card closes signing and only the signer can revoke through the bridge', async ({ page }) => {
  await page.goto('/')
  await login(page, 'appr1')
  await nav(page, 'Chờ duyệt').click()
  await openAssignedRequest(page, 'Bản phát hành staging')
  const frame = await openSigningFrame(page)
  await frame.getByRole('button', { name: 'Mô phỏng sai chủ thẻ' }).click()
  await expect(page.getByRole('alert')).toContainText('Thẻ sai chủ · appr2')
  await expect(page.locator('iframe[title="Dịch vụ thẻ ReleasePass"]')).toHaveCount(0)
  await page.getByRole('link', { name: 'Chi tiết yêu cầu', exact: true }).click()
  await signRequest(page)
  await page.getByRole('link', { name: 'Chi tiết yêu cầu', exact: true }).click()
  await page.getByRole('button', { name: 'Hủy lượt duyệt', exact: true }).click()
  const dialog = page.getByRole('dialog', { name: 'Hủy lượt duyệt' })
  await expect(dialog).toContainText('không gỡ APK đã cài')
  await dialog.getByLabel('Lý do').fill('Cần kiểm tra lại APK')
  await dialog.getByRole('button', { name: 'Lấy phiên ký hủy' }).click()
  const revoke = page.frameLocator('iframe[src*="/frame/revoke-approval?"]')
  await revoke.getByRole('button', { name: 'Mô phỏng xác thực PIN và ký hủy' }).click()
  await expect(page.getByRole('region', { name: 'Ký hủy lượt duyệt' }))
    .toContainText('Đã hủy lượt duyệt', { timeout: 12_000 })
  await expect(page.getByRole('button', { name: 'Hủy lượt duyệt', exact: true })).toHaveCount(0)
})
