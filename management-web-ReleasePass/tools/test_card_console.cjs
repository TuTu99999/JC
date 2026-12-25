/* Browser acceptance against the isolated native Oracle fixture, no mock card. */
const { chromium } = require('../web/node_modules/@playwright/test');
const assert = require('node:assert/strict');
const http = require('node:http');

(async () => {
  let parentServer = null;
  // Use a real loopback document. A route.fulfill parent has no local network
  // address space in Chromium and incorrectly triggers private-network CORS.
  const candidate = http.createServer((_, response) => {
    response.setHeader('Content-Type', 'text/html; charset=utf-8');
    response.end('<!doctype html><h1>Thẻ của tôi · 5173</h1>');
  });
  await new Promise((resolve, reject) => {
    candidate.once('error', error => error.code === 'EADDRINUSE' ? resolve() : reject(error));
    candidate.listen(5173, '127.0.0.1', () => { parentServer = candidate; resolve(); });
  });
  const browser = await chromium.launch({ channel: 'msedge', headless: true });
  try {
    const page = await browser.newPage({ viewport: { width: 1180, height: 900 } });
    const errors = [];
    const consoleErrors = [];
    page.on('console', message => { if (message.type() === 'error') consoleErrors.push(message.text()); });
    page.on('pageerror', error => errors.push(error.message));
    await page.goto(process.argv[2] + '/card-console');
    await page.getByLabel('Tài khoản', { exact: true }).fill('approver');
    await page.getByLabel('Mật khẩu', { exact: true }).fill('test');
    await page.getByRole('button', { name: 'Đăng nhập', exact: true }).click();
    await page.getByRole('button', { name: 'Kết nối', exact: true }).click();
    await page.getByText('Đã kết nối · Thẻ đã được cấp', { exact: true }).waitFor();
    assert.equal(await page.locator('#tries').textContent(), '3');
    await page.getByLabel('PIN hiện tại', { exact: true }).fill('000000');
    await page.getByRole('button', { name: 'Xác thực PIN', exact: true }).click();
    await page.getByText('PIN không đúng. Còn 2 lần thử.', { exact: true }).waitFor();
    assert.equal(await page.locator('#tries').textContent(), '2');
    await page.getByLabel('PIN hiện tại', { exact: true }).fill('123456');
    await page.getByRole('button', { name: 'Xác thực PIN', exact: true }).click();
    await page.getByText('Xác thực PIN thành công. Hồ sơ đã được đọc từ thẻ.', { exact: true }).waitFor();
    assert.equal(await page.getByLabel('Họ tên', { exact: true }).inputValue(), 'Pham Khac Tu');
    assert.equal(await page.getByLabel('PIN hiện tại', { exact: true }).inputValue(), '');
    assert.equal(await page.getByLabel('Họ tên', { exact: true }).getAttribute('readonly'), '');
    assert.equal(await page.locator('#photo-file').count(), 0);
    await page.getByLabel('Email', { exact: true }).fill('console-test@example.test');
    await page.getByRole('button', { name: 'Lưu email lên thẻ', exact: true }).click();
    await page.getByText('Đã lưu và đọc lại hồ sơ từ thẻ Oracle thành công.', { exact: true }).waitFor();
    await page.getByRole('button', { name: 'Đọc hồ sơ từ thẻ', exact: true }).click();
    await page.getByText('Đã đọc hồ sơ từ thẻ Oracle.', { exact: true }).waitFor();
    assert.equal(await page.getByLabel('Họ tên', { exact: true }).inputValue(), 'Pham Khac Tu');
    assert.equal(await page.getByLabel('Email', { exact: true }).inputValue(), 'console-test@example.test');
    assert.equal(await page.locator('#change-form').isVisible(), false);
    await page.getByRole('button', { name: 'Đăng xuất', exact: true }).click();
    await page.goto('about:blank');
    await page.goto(process.argv[2] + '/card-console#view=pin');
    await page.getByLabel('Tài khoản', { exact: true }).fill('approver');
    await page.getByLabel('Mật khẩu', { exact: true }).fill('test');
    await page.getByRole('button', { name: 'Đăng nhập', exact: true }).click();
    await page.getByText('Chưa kết nối thẻ. Kết nối tại khu vực kết nối chung trước khi đổi PIN.', { exact: true }).waitFor();
    assert.equal(await page.locator('#old-pin').isDisabled(), true);
    assert.equal(await page.locator('#pin-connect').count(), 0);
    await page.locator('#connect').click();
    await page.getByText('Đã kết nối · Thẻ đã được cấp', { exact: true }).waitFor();
    assert.equal(await page.locator('#change-form').isVisible(), true);
    assert.equal(await page.locator('#profile-panel').isVisible(), false);
    assert.equal(await page.locator('#owner-tools').isVisible(), false);
    await page.getByLabel('PIN cũ', { exact: true }).fill('123456');
    await page.locator('#new-pin').fill('654321');
    await page.getByLabel('Nhập lại PIN mới', { exact: true }).fill('654322');
    await page.getByRole('button', { name: 'Đổi PIN trên thẻ', exact: true }).click();
    await page.locator('#pin-feedback').filter({ hasText: 'Hai lần nhập PIN mới chưa trùng nhau.' }).waitFor();
    await page.getByLabel('PIN cũ', { exact: true }).fill('123456');
    await page.locator('#new-pin').fill('654321');
    await page.getByLabel('Nhập lại PIN mới', { exact: true }).fill('654321');
    await page.getByRole('button', { name: 'Đổi PIN trên thẻ', exact: true }).click();
    await page.locator('#pin-feedback').filter({ hasText: 'Đổi PIN và mã hóa lại dữ liệu thành công.' }).waitFor();
    assert.equal(await page.locator('#change-pin').isDisabled(), true);
    assert.equal(await page.locator('#old-pin').isDisabled(), true);
    assert.ok((await page.locator('#pin-ready').textContent()).includes('PIN MỚI'));
    const pinTrace = await page.locator('#trace').textContent();
    for (const secret of ['123456', '654321', '31 32 33 34 35 36', '36 35 34 33 32 31'])
      assert.ok(!pinTrace.includes(secret), 'PIN entered change trace');
    await page.getByRole('button', { name: 'Đăng xuất', exact: true }).click();
    await page.goto('about:blank');
    await page.goto(process.argv[2] + '/card-console');
    await page.getByLabel('Tài khoản', { exact: true }).fill('approver');
    await page.getByLabel('Mật khẩu', { exact: true }).fill('test');
    await page.getByRole('button', { name: 'Đăng nhập', exact: true }).click();
    await page.locator('#connect').click();
    await page.getByText('Đã kết nối · Thẻ đã được cấp', { exact: true }).waitFor();
    await page.getByLabel('PIN hiện tại', { exact: true }).fill('654321');
    await page.getByRole('button', { name: 'Xác thực PIN', exact: true }).click();
    await page.getByText('Xác thực PIN thành công. Hồ sơ đã được đọc từ thẻ.', { exact: true }).waitFor();
    assert.equal(await page.getByLabel('PIN hiện tại', { exact: true }).inputValue(), '');
    const trace = await page.locator('#trace').textContent();
    for (const secret of ['123456', '654321', '31 32 33 34 35 36', '36 35 34 33 32 31'])
      assert.ok(!trace.includes(secret), 'PIN entered trace: ' + secret);
    assert.ok(trace.includes('9000'));
    assert.equal(await page.evaluate(() => localStorage.length + sessionStorage.length), 0);
    await page.screenshot({ path: process.argv[3], fullPage: true });
    await page.getByRole('button', { name: 'Đăng xuất', exact: true }).click();
    await page.getByRole('heading', { name: 'Đăng nhập ứng dụng thẻ', exact: true }).waitFor();
    assert.equal(await page.locator('#trace').textContent(), '');
    // Admin controls identity/photo changes; the card owner supplies the PIN.
    await page.goto('about:blank');
    await page.goto(process.argv[2] + '/card-console#view=card');
    await page.getByLabel('Tài khoản', { exact: true }).fill('admin');
    await page.getByLabel('Mật khẩu', { exact: true }).fill('test');
    await page.getByRole('button', { name: 'Đăng nhập', exact: true }).click();
    await page.locator('#admin-profile-panel').waitFor();
    await page.getByRole('button', { name: 'Kết nối', exact: true }).click();
    await page.locator('#card-owner').filter({ hasText: 'approver' }).waitFor();
    assert.equal(await page.locator('#enroll-photo').count(), 1);
    await page.locator('#admin-read-pin').fill('654321');
    await page.locator('#admin-read').click();
    await page.getByText('Đã xác thực chủ thẻ và đọc hồ sơ/ảnh. Admin sửa nội dung, chủ thẻ nhập lại PIN để ghi.', { exact: true }).waitFor();
    assert.equal(await page.locator('#admin-read-pin').inputValue(), '');
    assert.equal(await page.locator('#admin-employee').getAttribute('readonly'), '');
    await page.locator('#admin-name').fill('Pham Khac Tu - Admin UI');
    await page.locator('#admin-department').fill('QA');
    await page.locator('#admin-photo').setInputFiles(process.argv[4]);
    await page.getByText('Đã chọn ảnh. Kiểm tra ảnh trước khi lưu.', { exact: true }).waitFor();
    assert.equal(await page.locator('#admin-photo-preview').isVisible(), true);
    await page.locator('#admin-reason').fill('Cập nhật hồ sơ trong kiểm thử UI');
    await page.locator('#admin-write-pin').fill('654321');
    await page.locator('#admin-save').click();
    await page.getByText('Đã ghi, đọc lại hồ sơ/ảnh trên thẻ và đồng bộ lên hệ thống. PIN không được gửi tới backend.', { exact: true }).waitFor();
    assert.equal(await page.locator('#admin-write-pin').inputValue(), '');
    const adminTrace = await page.locator('#trace').textContent();
    for (const secret of ['654321', '36 35 34 33 32 31']) assert.ok(!adminTrace.includes(secret));
    await page.screenshot({ path: process.argv[3].replace('.png', '-admin.png'), fullPage: true });
    await page.getByRole('button', { name: 'Đăng xuất', exact: true }).click();
    // Same-origin-trusted parent on 5173 passes its in-memory session to the
    // isolated local iframe. The child must not revoke that parent on unload.
    const login = await page.request.post(process.argv[2] + '/card-console/login', {
      data: { username: 'approver', password: 'test' } });
    const session = await login.json();
    await page.goto('http://127.0.0.1:5173/__local_console_test');
    await page.waitForLoadState('networkidle');
    await page.evaluate(({ url, token }) => {
      const frame = document.createElement('iframe'); frame.title = 'Embedded card';
      frame.style.width = '1100px'; frame.style.height = '1000px';
      frame.addEventListener('load', () => frame.contentWindow.postMessage({
        type: 'releasepass-local-session', token }, new URL(url).origin));
      frame.src = url; document.body.replaceChildren(frame);
    }, { url: process.argv[2] + '/card-console', token: session.token });
    const embedded = page.frameLocator('iframe');
    try {
      await embedded.getByRole('button', { name: 'Kết nối', exact: true }).click({ timeout: 10000 });
    } catch (error) {
      const diagnostics = [];
      for (const frame of page.frames()) diagnostics.push({ url: frame.url(),
        message: await frame.locator('#message').textContent({ timeout: 1000 }).catch(() => ''),
        userPanel: await frame.locator('#workspace').isVisible().catch(() => false) });
      error.message += '\nFrame diagnostics: ' + JSON.stringify(diagnostics) + '\nErrors: ' + JSON.stringify(errors);
      process.stderr.write('Frame diagnostics: ' + JSON.stringify(diagnostics) + '\nErrors: ' + JSON.stringify(errors) + '\nBrowser errors: ' + JSON.stringify(consoleErrors) + '\n');
      throw error;
    }
    await embedded.getByText('Đã kết nối · Thẻ đã được cấp', { exact: true }).waitFor();
    await embedded.getByLabel('PIN hiện tại', { exact: true }).fill('654321');
    await embedded.getByRole('button', { name: 'Xác thực PIN', exact: true }).click();
    await embedded.getByText('Xác thực PIN thành công. Hồ sơ đã được đọc từ thẻ.', { exact: true }).waitFor();
    assert.equal(await embedded.getByLabel('Họ tên', { exact: true }).inputValue(), 'Pham Khac Tu - Admin UI');
    await page.reload();
    const valid = await page.request.get(process.argv[2] + '/card-console/auth/context', {
      headers: { Authorization: 'Bearer ' + session.token } });
    assert.equal(valid.status(), 200);
    await page.request.post(process.argv[2] + '/card-console/logout', {
      headers: { Authorization: 'Bearer ' + session.token } });
    assert.deepEqual(errors, []);
    process.stdout.write('Native browser: login, connect, wrong/right PIN, save/read profile, PIN change, reconnect and sanitized APDU passed.\n');
  } finally { await browser.close(); if (parentServer) await new Promise(resolve => parentServer.close(resolve)); }
})().catch(error => { process.stderr.write(error.stack + '\n'); process.exitCode = 1; });
