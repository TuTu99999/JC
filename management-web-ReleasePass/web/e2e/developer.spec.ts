import { signOut } from './sign-out'
import { fileURLToPath } from 'node:url'
import { expect, test, type Page } from '@playwright/test'
import { openAssignedRequest, signRequest } from './signing-flow'
import { confirmDeveloperSubmission } from './developer-submit-flow'

async function signIn(page: Page, username = 'dev1') {
  await page.goto('/')
  await login(page, username)
}

async function login(page: Page, username: string) {
  await page.getByLabel('Tên đăng nhập').fill(username)
  await page.getByLabel('Mật khẩu').fill('releasepass-demo')
  await page.getByRole('button', { name: 'Đăng nhập' }).click()
}

async function transitionRequest(page: Page, action: string, label: string, status: string) {
  if (action === 'submit' || action === 'resubmit') {
    expect((await confirmDeveloperSubmission(page, action)).status).toBe(status)
    return
  }
  const result = page.waitForResponse((response) => response.url().endsWith('/' + action)
    && response.request().method() === 'POST' && response.ok())
  await page.getByRole('button', { name: label, exact: true }).click()
  expect(await (await result).json()).toMatchObject({ status })
}

async function openEditor(page: Page) {
  await page.getByRole('navigation').getByRole('link', { name: 'Yêu cầu phát hành' }).click()
  await page.getByRole('link', { name: 'Tạo yêu cầu' }).click()
}

async function fillDraft(page: Page, reason: string) {
  await page.getByLabel('Bản APK').selectOption({ label: 'com.releasepass.demo · 1.1.0' })
  await page.getByRole('button', { name: 'Tiếp tục' }).click()
  await page.getByLabel('Môi trường').selectOption({ label: 'staging' })
  await page.getByLabel('Thiết bị').selectOption({ label: 'Android staging · emulator-5554' })
  await page.getByRole('form').getByLabel('Người duyệt').selectOption({ label: 'appr1' })
  await page.getByRole('button', { name: 'Tiếp tục' }).click()
  await page.getByLabel('Lý do').fill(reason)
}

test('validates, creates and submits a Developer draft after a manual retry', async ({ page }) => {
  const sends: { key: string | null; body: unknown }[] = []
  await page.exposeFunction('recordDraftAttempt', (attempt: { key: string | null; body: unknown }) => sends.push(attempt))
  await page.addInitScript(() => {
    const original = window.fetch.bind(window)
    let failed = false
    const browser = window as Window & { recordDraftAttempt?: (attempt: unknown) => Promise<number> }
    window.fetch = async (input, init) => {
      if (input === '/api/release-requests' && init?.method === 'POST') {
        await browser.recordDraftAttempt?.({ key: new Headers(init.headers).get('Idempotency-Key'), body: init.body })
        if (!failed) {
          failed = true
          const response = await original(input, init)
          if (response.ok) throw new TypeError('Response lost after the mock committed')
          return response
        }
      }
      return original(input, init)
    }
  })
  await signIn(page)
  await openEditor(page)
  await fillDraft(page, '')
  await page.getByRole('button', { name: 'Lưu bản nháp' }).click()
  await expect(page.getByText('Nhập lý do.')).toBeVisible()
  await page.getByLabel('Lý do').fill('Bản phát hành thử Phase 3')
  await page.getByRole('button', { name: 'Lưu bản nháp' }).click()
  await expect(page.getByRole('button', { name: 'Thử lại' })).toBeVisible()
  expect(sends).toHaveLength(1)
  await page.getByRole('button', { name: 'Thử lại' }).click()
  await expect(page.getByRole('heading', { name: 'Chi tiết yêu cầu' })).toBeVisible()
  expect(sends).toHaveLength(2)
  expect(sends[1]).toEqual(sends[0])
  expect(sends[0].key).toMatch(/^[0-9a-f-]{36}$/)
  expect(JSON.parse(String(sends[0].body))).toMatchObject({
    project_id: '00000000-0000-4000-8000-000000000101', reason: 'Bản phát hành thử Phase 3',
  })
  await transitionRequest(page, 'submit', 'Gửi duyệt', 'PENDING_APPROVAL')
  await expect(page.getByRole('button', { name: 'Sửa bản nháp' })).toHaveCount(0)
  await transitionRequest(page, 'withdraw', 'Rút yêu cầu', 'WITHDRAWN')
  await page.getByRole('navigation').getByRole('link', { name: 'Yêu cầu phát hành' }).click()
  await expect(page.getByRole('link', { name: 'Bản phát hành thử Phase 3', exact: true })).toHaveCount(1)
})

test('attaches HTTP 422 to the target field and handles a stale revision', async ({ page }) => {
  await page.addInitScript(() => {
    const original = window.fetch.bind(window)
    window.fetch = (input, init) => {
      if (input === '/api/release-requests' && init?.method === 'POST') {
        return Promise.resolve(Response.json({ error: {
          code: 'VALIDATION_ERROR', message: 'Invalid', details: {},
          field_errors: [{ field: 'reason', message: 'Lý do cần bổ sung.' }],
        } }, { status: 422, headers: { 'X-Correlation-ID': 'phase3-validation' } }))
      }
      return original(input, init)
    }
  })
  const login = page.waitForResponse((response) => response.url().endsWith('/api/auth/login') && response.ok())
  await signIn(page)
  const { token } = await (await login).json() as { token: string }
  await openEditor(page)
  await fillDraft(page, 'Lý do cần kiểm tra')
  await page.getByRole('button', { name: 'Lưu bản nháp' }).click()
  await expect(page.getByText('Lý do cần bổ sung.')).toBeVisible()
  await expect(page.locator('textarea')).toHaveAttribute('aria-invalid', 'true')
  await page.getByRole('button', { name: 'Hủy', exact: true }).click()

  await page.getByRole('link', { name: 'Kiểm tra bản mới' }).click()
  await page.getByRole('button', { name: 'Sửa bản nháp' }).click()
  const requestPath = '/api' + new URL(page.url()).pathname.replace('/requests/', '/release-requests/')
  const changed = await page.evaluate(async ({ requestPath, token }) => {
    const headers = { Authorization: 'Bearer ' + token }
    const data = await (await fetch(requestPath, { headers })).json()
    const response = await fetch(requestPath, {
      method: 'PUT', headers: { ...headers, 'Content-Type': 'application/json', 'Idempotency-Key': crypto.randomUUID() },
      body: JSON.stringify({ ...data, reason: 'Bản nháp đã được cập nhật' }),
    })
    return { status: response.status, revision: (await response.json()).revision }
  }, { requestPath, token })
  expect(changed).toEqual({ status: 200, revision: 2 })
  await page.getByRole('button', { name: 'Lưu bản nháp' }).click()
  await expect(page.getByRole('dialog', { name: 'Dữ liệu đã thay đổi' })).toBeVisible()
  await page.getByRole('button', { name: 'Đóng' }).click()
  await expect(page.getByText('Bản nháp đã được cập nhật')).toBeVisible()
  await expect(page.getByText(/^Revision /)).toHaveCount(0)
})

test('uploads an APK, creates a request from it, and submits as Developer', async ({ page }) => {
  const loggedIn = page.waitForResponse((response) => response.url().endsWith('/api/auth/login') && response.ok())
  await signIn(page, 'admin')
  const { token } = await (await loggedIn).json() as { token: string }
  const secondary = '00000000-0000-4000-8000-000000000102'
  const granted = await page.evaluate(async ({ token, secondary }) => {
    const response = await fetch('/api/projects/' + secondary + '/members', {
      method: 'POST',
      headers: { Authorization: 'Bearer ' + token, 'Content-Type': 'application/json', 'Idempotency-Key': crypto.randomUUID() },
      body: JSON.stringify({ user_id: '00000000-0000-4000-8000-000000000002', role: 'DEVELOPER' }),
    })
    return response.ok
  }, { token, secondary })
  expect(granted).toBe(true)
  await signOut(page)
  await login(page, 'dev1')
  await page.getByRole('combobox', { name: 'Dự án', exact: true }).selectOption(secondary)
  const nav = page.getByRole('navigation', { name: 'Điều hướng chính' })
  await nav.getByRole('link', { name: 'Kho APK' }).click()
  await page.getByRole('button', { name: 'Tải APK', exact: true }).click()
  const good = fileURLToPath(new URL('../../backend/tests/fixtures/apk/app-v1.apk', import.meta.url))
  const bad = fileURLToPath(new URL('../../backend/tests/fixtures/apk/app-otherkey.apk', import.meta.url))
  await page.getByLabel('Tệp APK').setInputFiles(bad)
  await page.getByRole('button', { name: 'Tải lên', exact: true }).click()
  await expect(page.getByText('APK không khớp chính sách dự án.')).toBeVisible()
  await page.getByLabel('Tệp APK').setInputFiles(good)
  const upload = page.waitForRequest((request) => request.method() === 'POST' && request.url().includes('/api/artifacts?'))
  await page.getByRole('button', { name: 'Tải lên', exact: true }).click()
  const sent = await upload
  expect(sent.headers()['content-type']).toBe('application/octet-stream')
  expect(sent.headers()['idempotency-key']).toMatch(/^[0-9a-f-]{36}$/)
  await expect(page.getByText(/Đã nhận com.releasepass.demo/)).toBeVisible()

  await page.getByRole('link', { name: 'Tạo yêu cầu từ APK này' }).click()
  await expect(page.getByLabel('Bản APK').locator('option:checked')).toHaveText(/com.releasepass.demo/)
  await page.getByRole('button', { name: 'Tiếp tục' }).click()
  await page.getByLabel('Môi trường').selectOption({ label: 'staging' })
  await page.getByLabel('Thiết bị').selectOption({ label: 'Android staging · emulator-5554' })
  await page.getByRole('form').getByLabel('Người duyệt').selectOption({ label: 'multi1' })
  await page.getByRole('button', { name: 'Tiếp tục' }).click()
  await page.getByLabel('Lý do').fill('Phát hành từ APK vừa tải')
  await page.getByRole('button', { name: 'Lưu bản nháp', exact: true }).click()
  expect((await confirmDeveloperSubmission(page)).status).toBe('PENDING_APPROVAL')
  await expect(page.getByRole('button', { name: 'Rút yêu cầu', exact: true })).toBeVisible()
  await expect(page.getByRole('link', { name: 'Xem và ký duyệt' })).toHaveCount(0)
  // Developers read deployments from their request detail; the menu has no lookup section.
  await expect(nav.getByRole('link', { name: 'Triển khai chỉ xem' })).toHaveCount(0)
  await expect(nav.getByRole('link', { name: 'Lịch sử' })).toHaveCount(0)
  await page.goto('/deployments')
  await expect(page.getByLabel('Thiết bị')).toBeVisible()
  await expect(page.getByRole('form', { name: 'Chuẩn bị triển khai' })).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'Chuẩn bị', exact: true })).toHaveCount(0)
})

test('dev_appr cannot sign their own submitted request through the UI or API', async ({ page }) => {
  const loginResponse = page.waitForResponse((response) => response.url().endsWith('/api/auth/login') && response.ok())
  await signIn(page, 'dev_appr')
  const { token } = await (await loginResponse).json() as { token: string }
  await openEditor(page)
  await fillDraft(page, 'Yêu cầu của dev_appr')
  await page.getByRole('button', { name: 'Lưu bản nháp', exact: true }).click()
  await confirmDeveloperSubmission(page)
  await expect(page.getByRole('heading', { name: 'Chi tiết yêu cầu' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Rút yêu cầu', exact: true })).toBeVisible()
  await expect(page.getByRole('link', { name: 'Xem và ký duyệt' })).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'Từ chối', exact: true })).toHaveCount(0)

  const requestId = new URL(page.url()).pathname.split('/').at(-1)!
  const outcomes = await page.evaluate(async ({ requestId, token }) => {
    const headers = { Authorization: 'Bearer ' + token, 'Content-Type': 'application/json' }
    const comparison = await (await fetch(`/api/release-requests/${requestId}/comparison`, { headers })).json()
    const cards = await (await fetch('/api/me/cards', { headers })).json()
    const body = JSON.stringify({ revision: 1, comparison_ack: true, comparison_version: comparison.comparison_version,
      card_id: cards[0].id })
    return Promise.all(['', '/v2'].map(async (version) => {
      const response = await fetch(`/api${version}/release-requests/${requestId}/signing-challenges`, {
        method: 'POST', headers: { ...headers, 'Idempotency-Key': crypto.randomUUID() }, body,
      })
      return { status: response.status, code: (await response.json()).error?.code }
    }))
  }, { requestId, token })
  expect(outcomes).toEqual(Array(2).fill({ status: 403, code: 'SELF_APPROVAL_FORBIDDEN' }))
  await page.evaluate((id) => {
    history.pushState(null, '', `/requests/${id}/sign`)
    dispatchEvent(new PopStateEvent('popstate'))
  }, requestId)
  await expect(page.getByRole('heading', { name: '403 — Không có quyền truy cập' })).toBeVisible()
})

test('starts a rollback from device history, signs a new approval and runs it', async ({ page }) => {
  test.setTimeout(60_000)
  const reason = 'Khôi phục bản staging đã kiểm tra'
  await signIn(page)
  const nav = page.getByRole('navigation', { name: 'Điều hướng chính' })
  await nav.getByRole('link', { name: 'Yêu cầu phát hành' }).click()
  await page.getByRole('link', { name: 'Rollback', exact: true }).click()
  await page.getByLabel('Lượt triển khai cũ').selectOption({ index: 1 })
  await expect(page.getByLabel('Lượt triển khai cũ').locator('option')).toHaveCount(2)
  await page.getByRole('button', { name: 'Tạo rollback' }).click()
  await expect(page.getByText('Rollback APK không rollback cơ sở dữ liệu.')).toBeVisible()
  await expect(page.getByText('Quay lại phiên bản trước')).toBeVisible()
  await page.getByRole('button', { name: 'Tiếp tục' }).click()
  await page.getByRole('form').getByLabel('Người duyệt').selectOption({ label: 'appr1' })
  await page.getByRole('button', { name: 'Tiếp tục' }).click()
  await page.getByLabel('Lý do').fill(reason)
  await page.getByRole('button', { name: 'Lưu bản nháp' }).click()
  await expect(page.getByRole('heading', { name: 'Chi tiết yêu cầu' })).toBeVisible()
  await expect(page.getByText(reason, { exact: true })).toBeVisible()
  await transitionRequest(page, 'submit', 'Gửi duyệt', 'PENDING_APPROVAL')

  await signOut(page)
  await login(page, 'appr1')
  await nav.getByRole('link', { name: 'Chờ duyệt', exact: true }).click()
  await openAssignedRequest(page, reason)
  await signRequest(page)
  await page.getByRole('link', { name: 'Chuẩn bị triển khai' }).click()
  const prepare = page.getByRole('form', { name: 'Chuẩn bị triển khai' })
  await expect(prepare.getByLabel('Lượt duyệt còn hiệu lực').locator('option:checked')).toHaveText(reason)
  await prepare.getByRole('button', { name: 'Chuẩn bị', exact: true }).click()
  const detail = page.getByRole('region', { name: 'Chi tiết triển khai' })
  await expect(detail.getByText('Khôi phục phiên bản lên Android staging')).toBeVisible()
  await detail.getByRole('button', { name: 'Triển khai lên Android staging', exact: true }).click()
  await detail.getByRole('button', { name: 'Xác nhận triển khai lên Android staging (giả lập)' }).click()
  await expect(detail.getByText('Thành công', { exact: true })).toBeVisible({ timeout: 15_000 })
})

test('MSW blocks self-approval and stale or invalid transitions and replays the original response', async ({ page }) => {
  const login = page.waitForResponse((response) => response.url().endsWith('/api/auth/login') && response.ok())
  await signIn(page, 'multi1')
  const { token } = await (await login).json() as { token: string }
  await expect(page.getByRole('heading', { name: /^(Tổng quan|Yêu cầu phát hành|Hàng chờ duyệt)$/ })).toBeVisible()

  const result = await page.evaluate(async (accessToken) => {
    const id = (n: number) => '00000000-0000-4000-8000-' + String(n).padStart(12, '0')
    const body = { project_id: id(101), artifact_id: id(701), environment_id: id(201), device_id: id(301), reason: 'Mock validation', approver_id: id(7) }
    async function post(path: string, payload: unknown, key: string = crypto.randomUUID()) {
      const response = await fetch('/api' + path, {
        method: 'POST',
        headers: { Authorization: 'Bearer ' + accessToken, 'Content-Type': 'application/json', 'Idempotency-Key': key },
        body: JSON.stringify(payload),
      })
      return { status: response.status, body: await response.json() }
    }
    const self = await post('/release-requests', body)
    const wrongRole = await post('/release-requests', { ...body, approver_id: id(6) })
    const key = crypto.randomUUID()
    const draftBody = { ...body, approver_id: id(3) }
    const first = await post('/release-requests', draftBody, key)
    const replay = await post('/release-requests', draftBody, key)
    const collision = await post('/release-requests', { ...draftBody, reason: 'Changed' }, key)
    const submit = '/release-requests/' + first.body.id + '/submit'
    const fakeProof = { confirmation_id: crypto.randomUUID(), signature_hex: '3006020101020101' }
    const stale = await post(submit, { revision: first.body.revision + 1, ...fakeProof })
    const unsigned = await post(submit, { revision: first.body.revision })
    const prepared = await post('/release-requests/' + first.body.id + '/submission-challenges', { revision: first.body.revision, action: 'submit' })
    const bridge = '/mock-bridge/submission-operations/' + prepared.body.id
    await post(bridge, { flow: 'submit-release', action: 'connect' })
    await post(bridge, { flow: 'submit-release', action: 'completed' })
    const sent = await fetch('/api/release-requests/' + first.body.id, { headers: { Authorization: 'Bearer ' + accessToken } }).then(response => response.json())
    const invalid = await post(submit, { revision: first.body.revision, ...fakeProof })
    return { self, wrongRole, first, replay, collision, stale, sent, invalid, unsigned }
  }, token)

  expect(result.self).toMatchObject({ status: 403, body: { error: { code: 'SELF_APPROVAL_FORBIDDEN' } } })
  expect(result.wrongRole).toMatchObject({ status: 403, body: { error: { code: 'APPROVER_MISMATCH' } } })
  expect(result.first.status).toBe(201)
  expect(result.replay).toEqual(result.first)
  expect(result.collision).toMatchObject({ status: 409, body: { error: { code: 'IDEMPOTENCY_KEY_CONFLICT' } } })
  expect(result.stale).toMatchObject({ status: 409, body: { error: { code: 'VERSION_CONFLICT' } } })
  expect(result.unsigned.status).toBe(422)
  expect(result.sent.status).toBe('PENDING_APPROVAL')
  expect(result.invalid).toMatchObject({ status: 409, body: { error: { code: 'INVALID_STATE' } } })
})
