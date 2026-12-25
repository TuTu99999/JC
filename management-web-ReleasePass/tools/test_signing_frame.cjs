/* Real bridge iframe + isolated Oracle card. All PINs below belong to test fixtures. */
const { chromium, expect } = require('../web/node_modules/@playwright/test');
let input = '';
process.stdin.on('data', chunk => { input += chunk });
process.stdin.on('end', async () => {
  const config = JSON.parse(input);
  const browser = await chromium.launch({ channel: 'msedge', headless: true });
  try {
    const page = await browser.newPage({ viewport: { width: config.width || 1280, height: 1000 } });
    const errors = []; let attempts = 0;
    page.on('pageerror', error => errors.push(error.message));
    page.on('request', request => { if (request.url().endsWith('/bridge/decisions/sign') && request.method() === 'POST') attempts++ });
    await page.goto('http://127.0.0.1:5173/login');
    await page.setContent('<!doctype html><html lang="vi"><meta name="viewport" content="width=device-width"><style>body{margin:24px;background:#f6f8fb;font:14px system-ui}main{max-width:820px;margin:auto;padding:24px;border:1px solid #cbd5e1;border-radius:16px;background:#fff}iframe{width:100%;height:320px;border:0}</style><main><h2>Xác nhận bằng PIN</h2><div id="mount"></div></main></html>');
    await page.evaluate(({ origin, operation, token }) => {
      window.signingEvents = [];
      const frame = document.createElement('iframe'); frame.id = 'signing';
      window.addEventListener('message', event => {
        const data = event.data;
        if (event.source !== frame.contentWindow || event.origin !== origin || data?.operation_id !== operation) return;
        window.signingEvents.push(data);
        if (data.status === 'ready') frame.contentWindow.postMessage({ type: 'releasepass.bridge.authorize', version: 1, flow: 'sign', operation_id: operation, token }, origin);
        if (data.type === 'releasepass.bridge.resize') frame.style.height = data.height + 'px';
      });
      frame.src = origin + '/frame/sign?op=' + operation + '&presentation=compact';
      document.querySelector('#mount').append(frame);
    }, config);
    const frame = page.frameLocator('#signing');
    // getByLabel reads the aria-hidden digit slots into the label text; assert the real
    // accessible name instead, so a revealed PIN is never announced as part of the label.
    const pin = frame.locator('#pin');
    await expect(pin).toHaveAccessibleName('PIN · 6 chữ số');
    const sign = frame.getByRole('button', { name: 'Ký duyệt', exact: true });
    await expect(pin).toBeVisible(); await expect(sign).toBeEnabled();
    await expect(frame.locator('.reader-section')).toBeHidden();
    await expect(frame.getByText('APDU của thao tác')).toHaveCount(0);
    await pin.fill('123456');
    await frame.getByRole('button', { name: 'Từ chối', exact: true }).click();
    await expect(pin).toHaveValue('');
    await expect.poll(() => page.evaluate(() => window.signingEvents.filter(event => event.action === 'reject').length)).toBe(1);
    expect(attempts).toBe(0);
    await pin.fill('123456');
    await frame.getByRole('button', { name: 'Quay lại', exact: true }).click();
    await expect(pin).toHaveValue('');
    await pin.fill('12'); await sign.click();
    await expect(frame.getByRole('status')).toHaveText('PIN phải gồm đúng 6 chữ số.');
    expect(attempts).toBe(0);
    for (let index = 0; index < (config.mode === 'locked' ? 3 : 2); index++) {
      await pin.fill('111111');
      await frame.getByRole('button', { name: 'Hiện PIN', exact: true }).press('Enter');
      await expect(pin).toHaveAttribute('type', 'text');
      await expect(pin).toHaveAccessibleName('PIN · 6 chữ số');
      await sign.click();
      await expect(pin).toHaveValue(''); await expect(pin).toHaveAttribute('type', 'password');
      if (index < 2) await expect(frame.getByRole('status')).toHaveText('PIN không đúng. Còn ' + (2 - index) + ' lần thử.');
    }
    if (config.mode === 'locked') {
      await expect(frame.getByRole('status')).toContainText('Thẻ đã khóa');
      await expect(sign).toBeDisabled(); await expect(pin).toBeDisabled();
      expect(attempts).toBe(3);
    } else {
      await pin.fill('123456'); await sign.click();
      await expect.poll(() => page.evaluate(() => window.signingEvents.some(event => event.status === 'completed'))).toBe(true);
      await expect(pin).toHaveValue(''); await expect(sign).toBeDisabled();
      expect(attempts).toBe(3);
    }
    const messages = await page.evaluate(() => JSON.stringify(window.signingEvents));
    expect(messages).not.toContain('111111'); expect(messages).not.toContain('123456');
    expect(errors).toEqual([]);
    console.log(JSON.stringify({ mode: config.mode, attempts, pin_never_in_messages: true, navigation_clears_pin: true, real_oracle: true }));
  } finally { await browser.close() }
}).on('error', error => { console.error(error.message); process.exitCode = 1 });
process.on('unhandledRejection', error => { console.error(error.message); process.exitCode = 1 });
