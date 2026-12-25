import { signOut } from './sign-out'
import { expect, test, type Page } from '@playwright/test'

const id = (value: number) => '00000000-0000-4000-8000-' + String(value).padStart(12, '0')
const project = id(101)
const runner = id(401)
const sampleDraft = { project_id: project, artifact_id: id(701), environment_id: id(201), device_id: id(301), reason: 'Nghiệm thu Phase 7' }
type Result = { status: number; code?: string; retryAfter: string | null; body: Record<string, unknown> }

async function http(page: Page, path: string, options: {
  token?: string; method?: string; body?: unknown; key?: string; bytes?: number[]
} = {}): Promise<Result> {
  return page.evaluate(async ({ path, token, method, body, bytes, key }) => {
    const headers = new Headers()
    if (token) headers.set('Authorization', 'Bearer ' + token)
    if (key) headers.set('Idempotency-Key', key)
    if (body !== undefined || bytes) headers.set('Content-Type', bytes ? 'application/octet-stream' : 'application/json')
    const response = await fetch('/api' + path, {
      headers, method: method ?? 'GET', body: bytes ? Uint8Array.from(bytes) : body === undefined ? undefined : JSON.stringify(body),
    })
    const data = await response.json().catch(() => ({}))
    return { status: response.status, code: data.error?.code, body: data, retryAfter: response.headers.get('Retry-After') }
  }, { path, ...options })
}

const post = (page: Page, path: string, token: string, body?: unknown, key = crypto.randomUUID()) =>
  http(page, path, { token, method: 'POST', body, key })

async function open(page: Page) {
  await page.goto('/')
  await expect(page.getByRole('heading', { name: 'Đăng nhập' })).toBeVisible()
}
async function tokenFor(page: Page, username: string) {
  const result = await http(page, '/auth/login', { method: 'POST', body: { username, password: 'releasepass-demo' } })
  expect(result.status).toBe(200)
  return String(result.body.token)
}
async function uiLogin(page: Page, username: string) {
  await page.getByLabel('Tên đăng nhập').fill(username)
  await page.getByLabel('Mật khẩu').fill('releasepass-demo')
  await page.getByRole('button', { name: 'Đăng nhập' }).click()
  await expect(page.getByRole('heading', { name: /^(Tổng quan|Yêu cầu phát hành|Hàng chờ duyệt)$/ })).toBeVisible()
}
async function newPending(page: Page, token: string, approverId: string) {
  const draft = await post(page, '/release-requests', token, { ...sampleDraft, approver_id: approverId })
  expect(draft.status).toBe(201)
  const requestId = String(draft.body.id)
  expect((await signedSubmit(page, requestId, token)).status).toBe('PENDING_APPROVAL')
  return requestId
}
// Submit now needs the Developer's card signature: open a challenge and let the mock bridge sign it.
async function signedSubmit(page: Page, requestId: string, token: string, revision = 1) {
  const prepared = await post(page, `/release-requests/${requestId}/submission-challenges`, token, { revision, action: 'submit' })
  expect(prepared.status).toBe(200)
  for (const action of ['connect', 'completed']) {
    expect((await post(page, '/mock-bridge/submission-operations/' + prepared.body.id, token, { flow: 'submit-release', action })).status).toBe(200)
  }
  return (await http(page, '/release-requests/' + requestId, { token })).body
}
const approvalPath = (requestId: string) => '/release-requests/' + requestId + '/approvals'

test('§6.1 assigns different capabilities in two new projects', async ({ page }) => {
  await open(page)
  const admin = await tokenFor(page, 'admin')
  const roles = ['DEVELOPER', 'APPROVER'] as const
  const projects: string[] = []
  const users: string[] = []
  for (const suffix of ['a', 'b']) {
    const created = await post(page, '/projects', admin, { name: 'Nghiệm thu ' + suffix })
    expect(created.status).toBe(201)
    projects.push(String(created.body.id))
    const account = await post(page, '/users', admin, { username: 'acceptance-' + suffix, password: 'releasepass-demo' })
    expect(account.status).toBe(201)
    users.push(String(account.body.id))
  }
  for (const [index, role] of roles.entries()) {
    for (const user_id of users) {
      const membership = await post(page, '/projects/' + projects[index] + '/members', admin, { user_id, role })
      expect(membership.status).toBe(200)
    }
  }
  const me = await http(page, '/me', { token: await tokenFor(page, 'acceptance-a') })
  expect(me.body.projects).toEqual(expect.arrayContaining(projects.map((project_id, index) =>
    expect.objectContaining({ project_id, roles: [roles[index]] }))))
  await uiLogin(page, 'acceptance-a')
  const picker = page.getByLabel('Dự án', { exact: true })
  const navigation = page.getByRole('navigation', { name: 'Điều hướng chính' })
  await picker.selectOption(projects[0])
  await expect(navigation.getByRole('link', { name: 'Kho APK' })).toBeVisible()
  await picker.selectOption(projects[1])
  await expect(navigation.getByRole('link', { name: 'Kho APK' })).toHaveCount(0)
  await expect(navigation.getByRole('link', { name: 'Chờ duyệt' })).toHaveCount(1)
})

test('§6.2–3 denies cross-role mutations and direct Approver admin navigation', async ({ page }) => {
  await open(page)
  const dev = await tokenFor(page, 'dev1')
  const approver = await tokenFor(page, 'appr1')
  const admin = await tokenFor(page, 'admin')
  const requestId = await newPending(page, dev, id(3))
  for (const token of [dev, admin]) {
    expect(await challengeFor(page, requestId, token, id(900))).toMatchObject({ status: 403 })
    expect(await post(page, '/deployments/prepare', token, { approval_id: id(802), runner_id: runner }))
      .toMatchObject({ status: 403 })
  }
  for (const token of [approver, admin]) {
    expect(await http(page, '/artifacts?project_id=' + project, { token, method: 'POST', bytes: [80, 75],
      key: crypto.randomUUID() })).toMatchObject({ status: 403 })
  }
  expect(await post(page, '/release-requests', approver, { ...sampleDraft, approver_id: id(4) }))
    .toMatchObject({ status: 403 })
  expect(await http(page, '/users', { token: approver })).toMatchObject({ status: 403 })
  await uiLogin(page, 'appr1')
  await page.evaluate(() => {
    history.pushState(null, '', '/admin/users')
    dispatchEvent(new PopStateEvent('popstate'))
  })
  await expect(page.getByRole('heading', { name: '403 — Không có quyền truy cập' })).toBeVisible()
})

async function challengeFor(page: Page, requestId: string, token: string, cardId: string, grouped = false, comparisonVersion?: string) {
  const comparison = await http(page, '/release-requests/' + requestId + '/comparison', { token })
  return post(page, `${grouped ? '/v2' : ''}/release-requests/${requestId}/signing-challenges`, token, {
    revision: 1, card_id: cardId, comparison_ack: true, comparison_version: comparisonVersion ?? comparison.body.comparison_version,
  })
}

function approvalFrame(page: Page, challengeId: unknown, action: 'connect' | 'completed') {
  return http(page, '/mock-bridge/approval-operations/' + String(challengeId), {
    method: 'POST', body: { flow: 'sign', action },
  })
}

async function completeSigning(page: Page, challenge: Result) {
  expect(challenge.status).toBe(200)
  expect(await approvalFrame(page, challenge.body.id, 'connect')).toMatchObject({ body: { status: 'card_connected' } })
  return approvalFrame(page, challenge.body.id, 'completed')
}

async function approvalFrom(page: Page, requestId: string, token: string) {
  let approvalId = ''
  await expect.poll(async () => {
    const result = await http(page, approvalPath(requestId), { token })
    const approvals = result.body as unknown as { id: string; status: string }[]
    approvalId = approvals.find(({ status }) => status === 'ISSUED')?.id ?? ''
    return approvalId
  }).not.toBe('')
  return approvalId
}

test('acceptance HTTP rejects cross-project and unauthenticated reads and enforces admin membership', async ({ page }) => {
  await open(page)
  const dev = await tokenFor(page, 'dev1')
  const admin = await tokenFor(page, 'admin')
  expect(await http(page, '/me')).toMatchObject({ status: 401, code: 'AUTH_INVALID' })
  expect(await http(page, '/release-requests?project_id=' + id(102), { token: dev })).toMatchObject({ status: 403, code: 'FORBIDDEN' })
  expect(await http(page, '/projects/' + id(102) + '/history', { token: dev })).toMatchObject({ status: 403, code: 'FORBIDDEN' })
  expect(await http(page, '/cards/' + id(901) + '/profile/photo', { token: dev })).toMatchObject({ status: 403, code: 'FORBIDDEN' })
  expect(await post(page, '/release-requests', admin, { ...sampleDraft, approver_id: id(3) })).toMatchObject({ status: 403, code: 'FORBIDDEN' })
  expect(await post(page, '/deployments/prepare', admin, { approval_id: id(802), runner_id: runner })).toMatchObject({ status: 403, code: 'FORBIDDEN' })
  expect((await post(page, '/auth/logout', dev)).status).toBe(204)
  expect(await http(page, '/me', { token: dev })).toMatchObject({ status: 401, code: 'AUTH_INVALID' })
  await uiLogin(page, 'dev1')
  await page.evaluate((path) => {
    history.pushState(null, '', path)
    dispatchEvent(new PopStateEvent('popstate'))
  }, '/projects/' + id(102) + '/artifacts')
  await expect(page.getByRole('heading', { name: '403 — Không có quyền truy cập' })).toBeVisible()
  await signOut(page)
  await uiLogin(page, 'admin')
  await expect(page.getByRole('navigation').getByRole('link', { name: 'Kho APK' })).toHaveCount(0)
  await page.evaluate((path) => {
    history.pushState(null, '', path)
    dispatchEvent(new PopStateEvent('popstate'))
  }, '/projects/' + project + '/artifacts')
  await expect(page.getByRole('heading', { name: 'Kho APK' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Tải lên', exact: true })).toHaveCount(0)
})

test('dev_appr cannot prepare their own approved request through the UI or API', async ({ page }) => {
  await open(page)
  const owner = await tokenFor(page, 'dev_appr')
  const approver = await tokenFor(page, 'appr1')
  const requestId = await newPending(page, owner, id(3))
  expect(await completeSigning(page, await challengeFor(page, requestId, approver, id(900))))
    .toMatchObject({ body: { status: 'completed' } })
  const approvalId = await approvalFrom(page, requestId, owner)
  expect(await post(page, '/deployments/prepare', owner, { approval_id: approvalId, runner_id: runner }))
    .toMatchObject({ status: 403, code: 'SELF_DEPLOY_FORBIDDEN' })

  await uiLogin(page, 'dev_appr')
  await page.getByRole('navigation').getByRole('link', { name: 'Triển khai', exact: true }).click()
  await expect(page.locator(`option[value="${approvalId}"]`)).toHaveCount(0)
})

test('acceptance does not offer expired approvals and HTTP rejects consumed, revoked and expired approvals', async ({ page }) => {
  await open(page)
  await uiLogin(page, 'appr2')
  await page.getByRole('navigation').getByRole('link', { name: 'Triển khai', exact: true }).click()
  await expect(page.getByRole('list', { name: 'Chuẩn bị triển khai' })).toContainText('Thiết bị chưa có lượt duyệt còn hiệu lực.')
  const preparer = await tokenFor(page, 'appr2')
  for (const [value, code] of [[802, 'APPROVAL_CONSUMED'], [803, 'APPROVAL_REVOKED'], [807, 'INVALID_STATE']] as const) {
    expect(await post(page, '/deployments/prepare', preparer, { approval_id: id(value), runner_id: runner }))
      .toMatchObject({ status: 409, code })
  }
})

test('acceptance HTTP denies another preparer and freeze blocks submit, prepare and app commit', async ({ page }) => {
  await open(page)
  const admin = await tokenFor(page, 'admin')
  const dev = await tokenFor(page, 'dev1')
  const approver = await tokenFor(page, 'appr1')
  const preparer = await tokenFor(page, 'appr2')
  const peer = await tokenFor(page, 'appr1')
  const requestId = await newPending(page, dev, id(3))
  const challenge = await challengeFor(page, requestId, approver, id(900))
  expect(await completeSigning(page, challenge)).toMatchObject({ status: 200, body: { status: 'completed' } })
  const approvalId = await approvalFrom(page, requestId, preparer)
  const job = await post(page, '/deployments/prepare', preparer, { approval_id: approvalId, runner_id: runner })
  expect(job.status).toBe(201)
  const jobId = String(job.body.id)
  expect((await http(page, '/deployments/' + jobId, { token: peer })).status).toBe(200)
  expect(await post(page, '/mock/handoff/run/' + jobId, peer)).toMatchObject({ status: 403, code: 'PREPARER_MISMATCH' })
  const memberPath = '/projects/' + project + '/members'
  expect((await http(page, memberPath + '/' + id(4) + '/APPROVER', {
    token: admin, method: 'DELETE', key: crypto.randomUUID(),
  })).status).toBe(204)
  expect(await post(page, '/mock/handoff/run/' + jobId, preparer)).toMatchObject({ status: 403, code: 'FORBIDDEN' })
  expect((await post(page, memberPath, admin, { user_id: id(4), role: 'APPROVER' })).status).toBe(200)
  await uiLogin(page, 'appr1')
  await page.getByRole('navigation').getByRole('link', { name: 'Triển khai', exact: true }).click()
  await page.locator(`main a[href^="/deployments/${jobId}"]`).first().click()
  await expect(page.getByRole('region', { name: 'Chi tiết triển khai' }).getByText('Đã chuẩn bị')).toBeVisible()
  await expect(page.getByRole('region', { name: 'Chạy triển khai trên app' })).toHaveCount(0)

  expect((await post(page, '/projects/' + project + '/freeze', admin, { expected_version: 1, reason: 'Nghiệm thu khóa' })).status).toBe(200)
  expect(await post(page, '/release-requests/' + id(502) + '/submission-challenges', dev, { revision: 1, action: 'submit' }))
    .toMatchObject({ status: 409, code: 'PROJECT_FROZEN' })
  expect(await post(page, '/deployments/prepare', preparer, { approval_id: approvalId, runner_id: runner })).toMatchObject({ status: 409, code: 'PROJECT_FROZEN' })
  expect(await post(page, '/mock/handoff/run/' + jobId, preparer)).toMatchObject({ status: 409, code: 'PROJECT_FROZEN' })
  expect((await post(page, '/projects/' + project + '/unfreeze', admin, { expected_version: 2, reason: 'Kết thúc kiểm tra' })).status).toBe(200)
  expect((await http(page, '/deployments/' + jobId, { token: preparer })).body.status).toBe('CANCELLED')
})

test('acceptance HTTP rejects duplicate people, wrong cards and insufficient quorum', async ({ page }) => {
  await open(page)
  const admin = await tokenFor(page, 'admin')
  const dev = await tokenFor(page, 'dev1')
  const approval = await tokenFor(page, 'appr1')
  const preparer = await tokenFor(page, 'appr2')
  const policy = await http(page, '/projects/' + project + '/approval-policy', { token: admin, method: 'PUT',
    key: crypto.randomUUID(), body: { expected_version: 1, environments: [{ environment_id: id(201), required_approvals: 2 }] } })
  expect(policy.status).toBe(200)
  expect(await post(page, '/v2/release-requests', dev, { ...sampleDraft, approver_ids: [id(3), id(3)] }))
    .toMatchObject({ status: 409, code: 'QUORUM_NOT_MET' })
  expect(await post(page, '/release-requests', dev, { ...sampleDraft, approver_id: id(3) }))
    .toMatchObject({ status: 409, code: 'QUORUM_NOT_MET' })

  const draft = await post(page, '/v2/release-requests', dev, { ...sampleDraft, approver_ids: [id(3), id(4)] })
  expect(draft.status).toBe(201)
  const requestId = String(draft.body.id)
  const submitted = await signedSubmit(page, requestId, dev)
  expect(submitted.status).toBe('PENDING_APPROVAL')
  const approval_group_id = submitted.approval_group_id
  expect(await challengeFor(page, requestId, approval, id(900), true, '0'.repeat(64)))
    .toMatchObject({ status: 409, code: 'COMPARISON_STALE' })
  expect(await challengeFor(page, requestId, approval, id(901), true))
    .toMatchObject({ status: 403, code: 'FORBIDDEN' })
  const challenge = await challengeFor(page, requestId, approval, id(900), true)
  expect(await completeSigning(page, challenge)).toMatchObject({ status: 200, body: { status: 'completed' } })
  const approvalId = await approvalFrom(page, requestId, preparer)
  expect(await post(page, '/v2/deployments/prepare', preparer, { approval_group_id, runner_id: runner }))
    .toMatchObject({ status: 409, code: 'QUORUM_NOT_MET' })
  expect(await post(page, '/deployments/prepare', preparer, { approval_id: approvalId, runner_id: runner }))
    .toMatchObject({ status: 409, code: 'APPROVAL_GROUP_INVALID' })
})

test('acceptance shows backup 503, disables another mutation and keeps GET available', async ({ page }) => {
  await open(page)
  await uiLogin(page, 'dev1')
  const admin = await tokenFor(page, 'admin')
  const dev = await tokenFor(page, 'dev1')
  await page.getByRole('navigation').getByRole('link', { name: 'Yêu cầu phát hành' }).click()
  await page.getByRole('link', { name: 'Kiểm tra bản mới' }).click()
  expect((await post(page, '/mock/maintenance', admin, { enabled: true })).status).toBe(204)
  // The submit button first asks for a signing challenge; backup mode refuses it.
  const response = page.waitForResponse((item) => item.url().endsWith('/submission-challenges'))
  const submit = page.getByRole('button', { name: 'Ký xác nhận và gửi duyệt', exact: true })
  await submit.click()
  expect((await response).status()).toBe(503)
  await expect(page.getByText('Hệ thống đang sao lưu. Tạm thời chỉ xem.', { exact: true }).first()).toBeVisible()
  await expect(submit).toBeDisabled()
  const blocked = await post(page, '/release-requests/' + id(502) + '/submit', dev, { revision: 1 })
  expect(blocked).toMatchObject({ status: 503, code: 'BACKUP_IN_PROGRESS', retryAfter: expect.stringMatching(/^\d+$/) })
  expect((await http(page, '/release-requests/' + id(502), { token: dev })).status).toBe(200)
})

test('acceptance HTTP verifies changed APK bytes', async ({ page }) => {
  await open(page)
  const dev = await tokenFor(page, 'dev1')
  const evidence = await http(page, '/release-requests/' + id(501) + '/verification-tests', {
    token: dev, method: 'POST', key: crypto.randomUUID(), bytes: [80, 75, 1, 2],
  })
  expect(evidence).toMatchObject({ status: 200, body: { artifact_hash_valid: { ok: false }, can_deploy: false } })

})

test('acceptance repeated signatures do not need signing credits', async ({ page }) => {
  await open(page)
  const dev = await tokenFor(page, 'dev1')
  const approver = await tokenFor(page, 'appr2')
  const first = await newPending(page, dev, id(4))
  const second = await newPending(page, dev, id(4))
  for (const request of [first, second]) {
    const challenge = await challengeFor(page, request, approver, id(901))
    expect((await completeSigning(page, challenge)).status).toBe(200)
  }
  const decisions = await Promise.all([first, second].map((requestId) => http(page, '/release-requests/' + requestId, { token: dev })))
  expect(decisions.map(({ body }) => body.status)).toEqual(['APPROVED', 'APPROVED'])
})
