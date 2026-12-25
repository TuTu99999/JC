/* Opt-in acceptance against running localhost services. Reads no card/PIN data. */
const { chromium, expect } = require('../web/node_modules/@playwright/test');
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const root = path.resolve(__dirname, '../..');
const output = path.resolve(__dirname, '../.runtime/diagnostics');
const options = process.env.DIAGNOSTIC_LIVE_CONFIG ? JSON.parse(fs.readFileSync(process.env.DIAGNOSTIC_LIVE_CONFIG, 'utf8')) : null;
const base = options?.backend || 'http://127.0.0.1:8001';
const web = options?.web || 'http://127.0.0.1:5173';
const credentials = options?.credentials || JSON.parse(fs.readFileSync(path.join(root, 'data/demo-credentials.json'), 'utf8')).accounts;
const role = process.env.LIVE_ROLE || 'developer';
assert.ok(['developer', 'approver'].includes(role));

(async () => {
  let browser;
  try {
    browser = await chromium.launch({ channel: 'chrome', headless: true });
    const page = await browser.newPage({ viewport: { width: 1440, height: 1050 } });
    const errors = [];
    page.on('pageerror', (error) => errors.push(error.message));
    await page.goto(web + '/login');
    await page.getByLabel('Tên đăng nhập', { exact: true }).fill(role);
    await page.getByLabel('Mật khẩu', { exact: true }).fill(credentials[role].password);
    const loginResponse = page.waitForResponse((r) => r.url().includes('/auth/login') && r.request().method() === 'POST');
    await page.getByRole('button', { name: 'Đăng nhập', exact: true }).click();
    const login = await loginResponse;
    assert.equal(login.status(), 200, 'Demo login failed; no password printed');
    const token = (await login.json()).token;
    const api = async (route) => {
      const response = await fetch(base + route, { headers: { Authorization: 'Bearer ' + token } });
      assert.equal(response.status, 200, `Read ${route} failed with ${response.status}`);
      return response.json();
    };
    const user = await api('/me');
    let deployment = options?.deployment_id ? await api('/deployments/' + options.deployment_id) : null;
    for (const project of deployment ? [] : user.projects) {
      if (!project.capabilities.includes('diagnostics.create')) continue;
      const history = await api(`/projects/${project.project_id}/history`);
      deployment = history.deployments.filter((j) => j.status === 'SUCCEEDED'
        && history.requests.some((r) => r.id === j.request_id && (role === 'approver' || r.requester_id === user.id)))
        .sort((a, b) => (b.finished_at ?? 0) - (a.finished_at ?? 0))[0];
      if (deployment) break;
    }
    assert.ok(deployment, 'No existing successful deployment owned by demo Developer; no records were invented');
    const route = `/deployments/${deployment.id}/investigation`;
    await page.goto(web + route);
    await expect(page.getByRole('heading', { name: 'Điều tra sự cố', exact: true })).toBeVisible();
    await page.getByRole('button', { name: /^(Điều tra sự cố|Phân tích lại)$/ }).click();
    await page.getByLabel('Sự cố gặp phải').fill('Kiểm tra demo sau triển khai: chưa ghi nhận lỗi cụ thể. Chỉ đối chiếu bằng chứng hiện có, không giả định có lỗi.');
    const createdResponse = page.waitForResponse((r) => r.url().endsWith(`/deployments/${deployment.id}/diagnostic-cases`) && r.request().method() === 'POST');
    await page.getByRole('dialog').getByRole('button', { name: 'Bắt đầu điều tra', exact: true }).click();
    const created = await createdResponse;
    assert.ok([200, 202].includes(created.status()), 'Case creation failed');
    const first = await created.json();
    // Close the page midway. The independent worker must continue the saved job.
    await page.goto('about:blank');
    let result;
    for (let attempt = 0; attempt < 100; attempt++) {
      result = await api(`/diagnostic-cases/${first.id}`);
      if (!['QUEUED', 'COLLECTING', 'ANALYZING', 'REVIEWING'].includes(result.status)) break;
      await new Promise((resolve) => setTimeout(resolve, 2000));
    }
    assert.ok(['COMPLETED', 'PARTIAL', 'INSUFFICIENT_EVIDENCE'].includes(result.status), `Investigation ended ${result.status}: ${result.error_code}`);
    assert.equal(result.agents.length, 3);
    assert.ok(result.agents.every((a) => a.status === 'COMPLETED'), 'A real agent did not complete');
    await page.goto(web + route + '?case=' + result.id);
    await expect(page.getByRole('button', { name: 'Tải báo cáo tổng hợp', exact: true })).toBeVisible();
    await page.waitForTimeout(1100); // Export must keep the saved timestamp, not this later click time.
    const downloadEvent = page.waitForEvent('download');
    downloadEvent.catch(() => {});
    const pdfResponseEvent = page.waitForResponse((r) => r.url().includes(`/diagnostic-cases/${result.id}/report?`) && r.request().method() === 'GET');
    await page.getByRole('button', { name: 'Tải báo cáo tổng hợp', exact: true }).click();
    const pdfResponse = await pdfResponseEvent;
    const pdfBytes = await pdfResponse.body();
    assert.equal(pdfResponse.status(), 200, 'PDF download HTTP status');
    assert.ok(pdfBytes.subarray(0, 5).equals(Buffer.from('%PDF-')), `PDF HTTP body invalid: ${pdfBytes.length} bytes; ${pdfResponse.headers()['content-type']}`);
    const download = await downloadEvent;
    const stamp = /^ReleasePass_Bao-cao-su-co_(\d{2})-(\d{2})-(\d{4})_(\d{2})-(\d{2})-(\d{2})_v\d+\.pdf$/.exec(download.suggestedFilename());
    assert.ok(stamp, 'Report filename must contain full generation timestamp');
    assert.equal(Date.UTC(+stamp[3], +stamp[2] - 1, +stamp[1], +stamp[4] - 7, +stamp[5], +stamp[6]) / 1000, result.updated_at);
    await download.saveAs(path.join(output, 'live-web.pdf'));
    assert.equal(await download.failure(), null);
    assert.equal(fs.statSync(path.join(output, 'live-web.pdf')).size, pdfBytes.length, 'Saved browser PDF differs from HTTP response');
    await expect(page.getByRole('heading', { name: 'Bằng chứng', exact: true })).toBeVisible();
    await page.screenshot({ path: path.join(output, 'live-web-desktop.png'), fullPage: true });
    await page.setViewportSize({ width: 390, height: 844 });
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    await page.screenshot({ path: path.join(output, 'live-web-mobile.png'), fullPage: true });
    const after = await api(`/deployments/${deployment.id}`);
    assert.equal(after.status, deployment.status);
    assert.deepEqual(errors, []);
    fs.writeFileSync(path.join(output, 'live-web.json'), JSON.stringify({ case_id: result.id, deployment_id: deployment.id,
      status: result.status, collector: result.error_code, agents: result.agents, browser_errors: errors,
      deployment_status_unchanged: true, continued_after_navigation: true, isolated_test_schema: !!options, pdf_download: true }, null, 2));
    console.log('PASS live UI + collector + three real 9Router agents + PDF; deployment status unchanged:', result.status);
  } finally { if (browser) await browser.close(); }
})().catch((error) => { console.error(error.message); process.exitCode = 1; });
