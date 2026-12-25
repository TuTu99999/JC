import { signOut } from './sign-out'
import { fileURLToPath } from 'node:url'
import { expect, test, type Page } from '@playwright/test'
import { openAssignedRequest, signRequest } from './signing-flow'
import { confirmDeveloperSubmission } from './developer-submit-flow'

async function login(page: Page, username: string) {
  await page.getByLabel('Tên đăng nhập').fill(username)
  await page.getByLabel('Mật khẩu').fill('releasepass-demo')
  await page.getByRole('button', { name: 'Đăng nhập' }).click()
  await expect(page.getByRole('heading', { name: /^(Tổng quan|Yêu cầu phát hành|Hàng chờ duyệt)$/ })).toBeVisible()
}
function nav(page: Page, name: string) {
  return page.getByRole('navigation', { name: 'Điều hướng chính' }).getByRole('link', { name, exact: true })
}
async function switchAccount(page: Page, username: string) {
  await signOut(page)
  await login(page, username)
}

test('phase6 profile uses an authenticated blob and reports a legacy card', async ({ page }) => {
  await page.goto('/')
  await login(page, 'appr1')
  const image = page.getByRole('img', { name: 'Ảnh hồ sơ đã đồng bộ' })
  const photo = page.waitForRequest((request) => request.url().endsWith('/api/me/profile/photo'))
  await nav(page, 'Thẻ của tôi').click()
  await page.getByRole('tab', { name: 'Hồ sơ' }).click()
  await expect(page.getByText('Bản đã đồng bộ')).toBeVisible()
  await expect(page.getByText('Người kiểm duyệt')).toBeVisible()
  await expect(image).toHaveAttribute('src', /^blob:/)
  await expect.poll(() => image.evaluate((element: HTMLImageElement) => element.naturalWidth)).toBeGreaterThan(0)
  expect((await (await photo).allHeaders()).authorization).toMatch(/^Bearer /)
  await switchAccount(page, 'multi1')
  await page.getByRole('combobox', { name: 'Dự án', exact: true }).selectOption({ label: 'P2-Other · Approver' })
  await nav(page, 'Thẻ của tôi').click()
  await page.getByRole('tab', { name: 'Hồ sơ' }).click()
  await expect(page.getByRole('alert').getByText('Thẻ cần được nâng cấp.')).toBeVisible()
})

test('phase6 comparison and verification display independent API checks and reject a changed copy', async ({ page }) => {
  await page.goto('/')
  await login(page, 'dev1')
  await nav(page, 'Yêu cầu phát hành').click()
  await page.getByRole('link', { name: 'Bản phát hành staging' }).click()
  await page.getByRole('link', { name: 'So sánh APK' }).click()
  await expect(page.getByRole('heading', { name: 'Bản đang cài' })).toBeVisible()
  await expect(page.getByTitle('android.permission.CAMERA', { exact: true })).toBeVisible()
  await expect(page.getByTitle('android.permission.VIBRATE', { exact: true })).toBeVisible()
  await page.goBack()
  await page.getByRole('link', { name: 'Bằng chứng' }).click()
  const original = page.getByRole('region', { name: 'Kết quả kiểm chứng' })
  await expect(original.getByRole('listitem').filter({ hasText: 'SHA-256 của APK' }).getByText('Đạt', { exact: true })).toBeVisible()
  const path = fileURLToPath(new URL('../../backend/tests/fixtures/apk/app-otherkey.apk', import.meta.url))
  await page.getByLabel('Bản sao APK').setInputFiles(path)
  await page.getByRole('button', { name: 'Kiểm chứng bản sao' }).click()
  const sample = page.getByRole('region', { name: 'Kết quả trên bản sao thử' })
  await expect(sample.getByRole('listitem').filter({ hasText: 'SHA-256 của APK' }).getByText('Không đạt', { exact: true })).toBeVisible()
  await expect(sample.getByText('Chưa đủ điều kiện triển khai')).toBeVisible()
  await page.getByRole('button', { name: 'Tải lại kiểm chứng' }).click()
  await expect(original.getByRole('listitem').filter({ hasText: 'SHA-256 của APK' }).getByText('Đạt', { exact: true })).toBeVisible()
})

async function releaseControl(page: Page) {
  await nav(page, 'Dự án').click()
  await page.getByRole('link', { name: 'P1-Demo', exact: true }).click()
  await page.getByRole('tab', { name: 'Phát hành' }).click()
}

async function signDual(page: Page, reason: string) {
  await nav(page, 'Chờ duyệt').click()
  await openAssignedRequest(page, reason)
  await signRequest(page)
}

test('phase6 quorum requires two independent approvers and prepares with the group ID', async ({ page }) => {
  test.setTimeout(65000)
  const reason = 'Cần hai lượt duyệt'
  await page.goto('/')
  await login(page, 'admin')
  await releaseControl(page)
  const policy = page.getByRole('form', { name: 'Chính sách duyệt theo môi trường' })
  await policy.getByLabel('staging').selectOption('2')
  const saved = page.waitForResponse((response) => response.url().endsWith('/approval-policy') && response.request().method() === 'PUT')
  await policy.getByRole('button', { name: 'Lưu chính sách duyệt' }).click()
  expect((await saved).ok()).toBe(true)

  await switchAccount(page, 'dev1')
  await nav(page, 'Yêu cầu phát hành').click()
  await page.getByRole('link', { name: 'Tạo yêu cầu' }).click()
  const draft = page.getByRole('form', { name: 'Tạo yêu cầu phát hành' })
  await draft.getByLabel('Bản APK').selectOption({ label: 'com.releasepass.demo · 1.1.0' })
  await draft.getByRole('button', { name: 'Tiếp tục' }).click()
  await draft.getByLabel('Môi trường').selectOption({ label: 'staging' })
  await draft.getByLabel('Thiết bị').selectOption({ label: 'Android staging · emulator-5554' })
  await draft.locator('select[name=approver_id]').selectOption({ label: 'appr1' })
  await expect(draft.getByLabel('Người duyệt thứ hai').getByRole('option', { name: 'appr1', exact: true })).toHaveCount(0)
  await draft.getByLabel('Người duyệt thứ hai').selectOption({ label: 'appr2' })
  await draft.getByRole('button', { name: 'Tiếp tục' }).click()
  await draft.getByLabel('Lý do').fill(reason)
  await draft.getByRole('button', { name: 'Lưu bản nháp' }).click()
  await expect(page.getByRole('heading', { name: 'Chi tiết yêu cầu', exact: true })).toBeVisible()
  const submitted = await confirmDeveloperSubmission(page)
  expect(submitted.approver_ids).toHaveLength(2)
  expect(submitted.signed_approver_ids).toEqual([])
  await expect(page.getByRole('region', { name: 'Thông tin yêu cầu' }).getByText('appr1, appr2', { exact: true })).toBeVisible()

  await switchAccount(page, 'appr1')
  await signDual(page, reason)
  await expect(page.getByText('1/2 người đã ký')).toBeVisible({ timeout: 15000 })
  await expect(page.getByText('Đang chờ những người duyệt còn lại.', { exact: true })).toBeVisible()
  await expect(page.getByRole('link', { name: 'Chuẩn bị triển khai' })).toHaveCount(0)
  await page.screenshot({ path: 'test-results/signing-result-quorum-blocked.png', fullPage: true })
  await switchAccount(page, 'appr2')
  await nav(page, 'Triển khai').click()
  await expect(page.getByText('Nhóm duyệt chưa đủ chữ ký hoặc đã mất hiệu lực.')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Chuẩn bị', exact: true })).toHaveCount(0)

  await switchAccount(page, 'appr2')
  await nav(page, 'Chờ duyệt').click()
  await expect(page.getByRole('row').filter({ hasText: reason })).toContainText('Đã ký 1/2')
  await openAssignedRequest(page, reason)
  await signRequest(page)
  await expect(page.getByText('2/2 người đã ký')).toBeVisible({ timeout: 15000 })
  await expect(page.getByRole('link', { name: 'Chuẩn bị triển khai', exact: true })).toBeVisible()

  await switchAccount(page, 'appr2')
  await nav(page, 'Triển khai').click()
  const prepare = page.getByRole('form', { name: 'Chuẩn bị triển khai' })
  await prepare.getByLabel('Lượt duyệt còn hiệu lực').selectOption({ label: reason })
  const response = page.waitForResponse((entry) => entry.url().endsWith('/v2/deployments/prepare') && entry.ok())
  await prepare.getByRole('button', { name: 'Chuẩn bị' }).click()
  const prepared = await response
  expect(prepared.request().postDataJSON()).toMatchObject({ approval_group_id: expect.any(String) })
  const { id: jobId } = await prepared.json() as { id: string }
  await expect(page.getByRole('button', { name: 'Triển khai lên Android staging', exact: true })).toBeEnabled()

  await switchAccount(page, 'admin')
  await releaseControl(page)
  await page.getByRole('button', { name: 'Khóa phát hành', exact: true }).click()
  const freeze = page.getByRole('dialog', { name: 'Khóa phát hành' })
  await freeze.getByLabel('Lý do').fill('Dừng nhóm đang chờ triển khai')
  await freeze.getByRole('button', { name: 'Xác nhận' }).click()
  await expect(page.getByText('Dự án đang khóa phát hành', { exact: true })).toBeVisible()
  // Preserve mock state while opening the internal route removed from Admin navigation.
  await page.evaluate(() => { history.pushState({}, '', '/deployments'); window.dispatchEvent(new PopStateEvent('popstate')) })
  await page.locator(`main a[href^="/deployments/${jobId}"]`).first().click()
  await expect(page.getByRole('region', { name: 'Chi tiết triển khai' }).getByText('Đã hủy', { exact: true })).toBeVisible()
})

test('phase6 freeze blocks submit while allowing draft edit and unlock does not revive the round', async ({ page }) => {
  test.setTimeout(50000)
  const reason = 'Rà soát APK trước phát hành'
  await page.goto('/')
  await login(page, 'admin')
  await releaseControl(page)
  await page.getByRole('button', { name: 'Khóa phát hành', exact: true }).click()
  const dialog = page.getByRole('dialog', { name: 'Khóa phát hành' })
  await dialog.getByRole('button', { name: 'Xác nhận' }).click()
  await expect(dialog.getByText('Nhập lý do.')).toBeVisible()
  await dialog.getByLabel('Lý do').fill(reason)
  await dialog.getByRole('button', { name: 'Xác nhận' }).click()
  await expect(page.getByRole('button', { name: 'Mở khóa phát hành' })).toBeVisible()

  await switchAccount(page, 'dev1')
  await nav(page, 'Kho APK').click()
  await expect(page.getByText(reason, { exact: true })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Tải APK', exact: true })).toBeEnabled()
  await nav(page, 'Yêu cầu phát hành').click()
  await page.getByRole('link', { name: 'Kiểm tra bản mới' }).click()
  await expect(page.getByText('Dự án đang khóa phát hành', { exact: true })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Ký xác nhận và gửi duyệt', exact: true })).toBeDisabled()
  await expect(page.getByRole('button', { name: 'Sửa bản nháp' })).toBeEnabled()

  await switchAccount(page, 'admin')
  await releaseControl(page)
  await page.getByRole('button', { name: 'Mở khóa phát hành' }).click()
  const unlock = page.getByRole('dialog', { name: 'Mở khóa phát hành' })
  await unlock.getByLabel('Lý do').fill('Đã rà soát xong')
  await unlock.getByRole('button', { name: 'Xác nhận' }).click()
  await expect(page.getByRole('button', { name: 'Khóa phát hành', exact: true })).toBeVisible()
  await switchAccount(page, 'dev1')
  await nav(page, 'Yêu cầu phát hành').click()
  await page.getByRole('link', { name: 'Bản phát hành staging' }).click()
  await expect(page.getByRole('button', { name: 'Gửi lại', exact: true })).toBeEnabled()
  expect((await confirmDeveloperSubmission(page, 'resubmit')).revision).toBe(2)
})

test('phase6 refreshes stale comparison and displays a first release without a baseline', async ({ page }) => {
  await page.goto('/')
  await login(page, 'dev1')
  await page.evaluate(() => {
    const original = window.fetch.bind(window)
    let refreshed = false
    document.addEventListener('click', (event) => {
      const button = event.target instanceof Element ? event.target.closest('button') : null
      if (button?.textContent?.trim() === 'Tải lại so sánh') refreshed = true
    }, true)
    window.fetch = async (input, init) => {
      if (typeof input !== 'string' || !input.endsWith('/comparison')) return original(input, init)
      if (!refreshed) {
        return Response.json({ error: { code: 'COMPARISON_STALE', message: 'Mock', details: {}, field_errors: [] } }, { status: 409 })
      }
      const response = await original(input, init)
      return Response.json({ ...await response.json(), baseline: null, base_deployment_id: null,
        permissions_added: [], permissions_removed: [] })
    }
  })
  await nav(page, 'Yêu cầu phát hành').click()
  await page.getByRole('link', { name: 'Bản phát hành staging' }).click()
  await page.getByRole('link', { name: 'So sánh APK' }).click()
  await expect(page.getByText('Bản so sánh đã cũ. Tải lại để xem phiên bản hiện tại.')).toBeVisible()
  await page.getByRole('button', { name: 'Tải lại so sánh' }).click()
  await expect(page.getByText('Chưa có bản nền.')).toBeVisible()
})

test('verification separates the valid signature from deployment eligibility', async ({ page }) => {
  await page.goto('/')
  await login(page, 'dev1')
  await nav(page, 'Yêu cầu phát hành').click()
  await page.getByRole('link', { name: 'Triển khai bản 1.0.0 trên staging' }).click()
  await page.getByRole('link', { name: 'Bằng chứng' }).click()
  const evidence = page.getByRole('region', { name: 'Kết quả kiểm chứng' })
  await expect(evidence.getByText('Chữ ký hợp lệ', { exact: true })).toBeVisible()
  await expect(evidence.getByText('Chưa đủ điều kiện triển khai', { exact: true })).toBeVisible()
  await expect(evidence.getByRole('heading', { name: 'Public key thẻ' }).first()).toBeVisible()
  await expect(evidence.getByRole('heading', { name: 'Chữ ký phê duyệt' }).first()).toBeVisible()
  await expect(evidence.getByText('Chi tiết kỹ thuật', { exact: true })).toHaveCount(0)
})
