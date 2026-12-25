/* Real bridge HTML/CSS/JS, isolated HTTP transport: never touches a user's card. */
const { chromium, expect } = require('../web/node_modules/@playwright/test');
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const { randomUUID } = require('node:crypto');
const assets = path.join(__dirname, 'oracle_bridge');
const cardId = 'RP-2026A-0042';
const checks = [];

(async () => {
  const server = http.createServer((request, response) => {
    const url = new URL(request.url, 'http://localhost');
    const file = url.pathname.startsWith('/frame/') ? 'frame_assets/index.html'
      : url.pathname === '/card-console' ? 'console_assets/index.html'
      : url.pathname.endsWith('/pin-input.js') ? 'pin_assets/pin-input.js'
      : url.pathname.endsWith('/pin-input.css') ? 'pin_assets/pin-input.css'
      : url.pathname === '/frame-assets/frame.js' ? 'frame_assets/frame.js'
      : url.pathname === '/frame-assets/frame.css' ? 'frame_assets/frame.css'
      : url.pathname === '/card-console/console.js' ? 'console_assets/console.js'
      : url.pathname === '/card-console/console.css' ? 'console_assets/console.css' : null;
    if (!file) { response.writeHead(404).end(); return; }
    response.setHeader('Content-Type', file.endsWith('.js') ? 'text/javascript; charset=utf-8' : file.endsWith('.css') ? 'text/css' : 'text/html; charset=utf-8');
    response.end(fs.readFileSync(path.join(assets, file)));
  });
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  const origin = `http://127.0.0.1:${server.address().port}`;
  const browser = await chromium.launch({ channel: 'chrome', headless: true });
  try {
    for (const width of [1440, 390]) {
      const context = await browser.newContext({ viewport: { width, height: 960 } });
      const page = await context.newPage();
      const errors = [];
      page.on('pageerror', error => errors.push(error.message));
      let flow, attempts = 0, mode = 'success';
      const calls = [];
      await context.route(origin + '/card-console/**', async route => {
        const pathname = new URL(route.request().url()).pathname;
        if (/\.(css|js)$/.test(pathname)) { await route.continue(); return; }
        const body = route.request().postDataJSON();
        calls.push({ path: pathname, body });
        const info = { personalized: flow !== 'enroll', card_id: cardId, user_id: 'owner', retries: 3 - attempts };
        if (pathname.endsWith('/decisions/sign') && mode === 'wrong') {
          attempts++;
          await route.fulfill({ status: 400, json: { detail: { code: 'PIN_INVALID', retries: 3 - attempts } } }); return;
        }
        const result = pathname.endsWith('/auth/context') ? { user: { id: 'owner', is_admin: false } }
          : pathname.endsWith('/bridge/readers') ? { readers: ['Oracle Java Card PCSC Reader 0'] }
          : pathname.endsWith('/bridge/session') || pathname.endsWith('/bridge/connect') || pathname.endsWith('/connection/connect') ? info
          : pathname.includes('/context/') ? { card_id: cardId }
          : (pathname.includes('/pin-reset-context/') || pathname.includes('/pin-unlock-context/')) ? { card_id: cardId, resume_only: false }
          : pathname.endsWith('/prepare-existing') ? { card_id: cardId, profile: { display_name: 'Test' } }
          : pathname.endsWith('/pin-unlock') ? { unlocked: true, card_id: cardId, pin_retries_remaining: 3 }
          : pathname.endsWith('/storage') ? { receipt_count: 0 } : {};
        await route.fulfill({ json: { result } });
      });
      await page.goto('http://127.0.0.1:5173/login');
      await page.setContent('<!doctype html><html lang="vi"><meta name="viewport" content="width=device-width"><style>body{margin:0;background:#f6f8fb;font:14px system-ui}section{box-sizing:border-box;width:calc(100% - 32px);max-width:480px;margin:32px auto;padding:24px;background:white;border:1px solid #cbd5e1;border-radius:16px}h2{margin:0 0 24px}iframe{display:block;width:100%;height:400px;border:0}</style><section><h2 id="heading">Đổi PIN</h2><div id="mount"></div></section></html>');
      async function open(next) {
        flow = next;
        calls.length = 0;
        attempts = 0;
        const op = ['change-pin', 'connect'].includes(flow) ? cardId : randomUUID();
        await page.evaluate(({ origin, flow, op }) => {
          document.querySelector('#mount').replaceChildren();
          const iframe = document.createElement('iframe');
          iframe.id = 'pin-test'; iframe.title = 'Thao tác PIN';
          iframe.src = `${origin}/frame/${flow}?op=${op}&presentation=compact`;
          window.addEventListener('message', event => {
            if (event.origin !== origin || event.source !== iframe.contentWindow || event.data?.operation_id !== op) return;
            if (event.data.status === 'ready') iframe.contentWindow.postMessage({ type: 'releasepass.bridge.authorize', version: 1, flow, operation_id: op, token: 'isolated-ui-test' }, origin);
            if (event.data.type === 'releasepass.bridge.resize') iframe.style.height = event.data.height + 'px';
          });
          document.querySelector('#mount').append(iframe);
        }, { origin, flow, op });
        const frame = page.frameLocator('#pin-test');
        if (next === 'unlock-pin') await expect(frame.locator('#unlock-summary')).toBeVisible();
        else await expect(frame.locator('#pin')).toBeVisible();
        await expect(frame.locator('#submit')).toBeEnabled();
        return frame;
      }
      let frame = await open('change-pin');
      for (const id of ['old', 'pin', 'confirm']) {
        const field = frame.locator('#' + id);
        await expect(field.locator('..').locator('.pin-code__slot')).toHaveCount(6);
        await expect(field).toHaveAttribute('maxlength', '6');
        await field.fill('');
        await field.pressSequentially('12a345678');
        await expect(field).toHaveValue('123456');
        await field.evaluate(input => {
          input.select(); const data = new DataTransfer(); data.setData('text', '654 3219');
          input.dispatchEvent(new ClipboardEvent('paste', { clipboardData: data, bubbles: true, cancelable: true }));
        });
        await expect(field).toHaveValue('654321');
        await expect(field.locator('..').locator('.pin-code__slots')).toHaveText('●●●●●●');
        await field.press('End'); await field.press('Backspace');
        await expect(field).toHaveValue('65432');
        await field.press('Home'); await field.press('Delete'); await field.pressSequentially('1');
        await expect(field).toHaveValue('15432');
      }
      expect(calls.filter(call => call.path.endsWith('/change-pin'))).toHaveLength(0);
      await frame.locator('#old').fill('123456');
      await frame.locator('#pin').fill('65432'); await frame.locator('#confirm').fill('65432');
      await frame.locator('#submit').click();
      await expect(frame.getByRole('status')).toContainText('6 chữ số');
      expect(calls.filter(call => call.path.endsWith('/change-pin'))).toHaveLength(0);
      await frame.locator('#old').fill('123456'); await frame.locator('#pin').fill('654321'); await frame.locator('#confirm').fill('654320');
      await frame.locator('#submit').click();
      await expect(frame.getByRole('status')).toContainText('PIN_CONFIRM_MISMATCH');
      expect(calls.filter(call => call.path.endsWith('/change-pin'))).toHaveLength(0);
      await frame.locator('#old').fill('123456'); await frame.locator('#pin').fill('654321'); await frame.locator('#confirm').fill('654321');
      await frame.locator('#submit').click();
      await expect(frame.getByRole('status')).toContainText('Thao tác đã hoàn tất');
      expect(calls.find(call => call.path.endsWith('/change-pin')).body).toEqual({ old_pin: '123456', new_pin: '654321' });
      for (const id of ['old', 'pin', 'confirm']) {
        await expect(frame.locator('#' + id)).toHaveValue('');
        await expect(frame.locator('#' + id).locator('..').locator('.pin-code__slots')).toHaveText('');
      }
      expect(await frame.locator('body').evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBe(true);
      await page.screenshot({ path: path.join(__dirname, '../.runtime', `pin-slots-${width}.png`), fullPage: true });
      for (const next of ['connect', 'enroll', 'reset-pin', 'profile-consent', 'sign', 'revoke-approval', 'unlock-pin']) {
        frame = await open(next);
        if (next === 'unlock-pin') {
          await expect(frame.locator('#pin')).toBeHidden();
          await frame.locator('#submit').click();
          await expect(frame.getByRole('status')).toContainText('Tiếp tục dùng PIN cũ');
          expect(calls.filter(call => call.path.endsWith('/pin-unlock')).at(-1).body).not.toHaveProperty('pin');
          continue;
        }
        await frame.locator('#pin').fill('123456');
        if (['enroll', 'reset-pin'].includes(next)) await frame.locator('#confirm').fill('123456');
        if (['sign', 'revoke-approval'].includes(next)) {
          await frame.locator('#toggle-pin').click();
          await expect(frame.locator('#pin').locator('..').locator('.pin-code__slots')).toHaveText('123456');
          await frame.locator('#toggle-pin').click();
          await expect(frame.locator('#pin').locator('..').locator('.pin-code__slots')).toHaveText('●●●●●●');
        }
        await frame.locator('#submit').click();
        await expect(frame.getByRole('status')).toContainText(next === 'connect' ? 'Đã xác thực' : next === 'reset-pin' ? 'Đã đặt PIN mới' : 'Thao tác đã hoàn tất');
        await expect(frame.locator('#pin')).toHaveValue('');
        await expect(frame.locator('#pin').locator('..').locator('.pin-code__slots')).toHaveText('');
      }
      mode = 'wrong'; frame = await open('sign');
      for (let i = 1; i <= 3; i++) {
        await frame.locator('#pin').fill('000000'); await frame.locator('#submit').click();
        await expect(frame.getByRole('status')).toContainText(i === 3 ? 'Thẻ đã khóa' : `Còn ${3 - i} lần thử`);
        await expect(frame.locator('#pin')).toHaveValue('');
      }
      await expect(frame.locator('#pin')).toBeDisabled();
      expect(calls.filter(call => call.path.endsWith('/decisions/sign'))).toHaveLength(3);
      expect(errors).toEqual([]);
      checks.push({ width, flows: 8, six_slots: true, paste_edit_backspace: true, no_auto_submit: true, cleared_after_submit: true, wrong_pin_lock_ui: true, no_overflow: true });
      await context.close();
    }
    const page = await browser.newPage();
    await page.goto(origin + '/card-console');
    await expect(page.locator('.pin-code')).toHaveCount(10);
    expect(await page.locator('input[inputmode="numeric"]').evaluateAll(inputs => inputs.every(input => input.maxLength === 6 && input.closest('.pin-code').querySelectorAll('.pin-code__slot').length === 6))).toBe(true);
    expect(await page.locator('#password').evaluate(input => input.closest('.pin-code'))).toBeNull();
    await page.close();
    console.log(JSON.stringify({ checks, console_pin_fields: 10, card_api: 'isolated; no real card or PIN used' }));
  } finally { await browser.close(); await new Promise(resolve => server.close(resolve)); }
})().catch(error => { console.error(error.message); process.exitCode = 1; });
