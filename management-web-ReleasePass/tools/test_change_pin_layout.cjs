/* Render the real bridge assets; intercept every card API so no real PIN/card is touched. */
const { chromium, expect } = require('../web/node_modules/@playwright/test');
const { randomUUID } = require('node:crypto');

(async () => {
  const browser = await chromium.launch({ channel: 'msedge', headless: true });
  const checks = [];
  try {
    for (const width of [1440, 390]) {
      const context = await browser.newContext({ viewport: { width, height: 960 } });
      const calls = [];
      const id = randomUUID();
      await context.route('http://127.0.0.1:8766/card-console/**', async route => {
        const path = new URL(route.request().url()).pathname;
        calls.push({ path, method: route.request().method() });
        const result = path.endsWith('/auth/context') ? { user: { is_admin: false } }
          : path.endsWith('/bridge/readers') ? { readers: ['Oracle Java Card PCSC Reader 0'] }
          : path.endsWith('/bridge/session') ? { personalized: true, card_id: id, user_id: 'layout-only', retries: 3 }
          : {};
        await route.fulfill({ json: { result } });
      });
      try {
        const page = await context.newPage();
        await page.goto('http://127.0.0.1:5173/login');
        await page.setContent('<!doctype html><html lang="vi"><meta name="viewport" content="width=device-width"><style>body{margin:0;background:#f6f8fb;font:14px system-ui}section{box-sizing:border-box;width:calc(100% - 48px);max-width:576px;margin:40px auto;padding:24px;background:white;border:1px solid #ccd8e3;border-radius:16px}h2{margin:0 0 20px;font-size:20px}iframe{display:block;width:100%;height:350px;border:0}</style><section><h2>Đổi PIN</h2><div id="mount"></div></section></html>');
        await page.evaluate(id => {
          const frame = document.createElement('iframe');
          frame.id = 'pin-frame';
          frame.src = 'http://127.0.0.1:8766/frame/change-pin?op=' + id + '&presentation=compact';
          window.addEventListener('message', event => {
            if (event.origin !== 'http://127.0.0.1:8766' || event.source !== frame.contentWindow || event.data?.operation_id !== id) return;
            if (event.data.status === 'ready') frame.contentWindow.postMessage({ type: 'releasepass.bridge.authorize', version: 1, flow: 'change-pin', operation_id: id, token: 'isolated-layout-test' }, event.origin);
            if (event.data.type === 'releasepass.bridge.resize') frame.style.height = event.data.height + 'px';
          });
          document.querySelector('#mount').append(frame);
        }, id);
        const frame = page.frameLocator('#pin-frame');
        await expect(frame.getByLabel('PIN hiện tại', { exact: true })).toBeVisible();
        await expect(frame.getByLabel('PIN mới · 6 chữ số', { exact: true })).toBeVisible();
        await expect(frame.getByLabel('Nhập lại PIN mới', { exact: true })).toBeVisible();
        const boxes = await frame.locator('#form').evaluate(form => ({
          outer: { left: form.getBoundingClientRect().left, width: form.getBoundingClientRect().width },
          viewport: innerWidth,
          controls: [...form.querySelectorAll('input,button')].filter(el => el.getClientRects().length > 0).map(el => {
            const b = el.getBoundingClientRect(); return { x: b.x, y: b.y, width: b.width, height: b.height };
          }),
        }));
        expect(boxes.outer.width).toBeLessThanOrEqual(420);
        expect(boxes.controls).toHaveLength(4);
        expect(Math.abs(boxes.outer.left + boxes.outer.width / 2 - boxes.viewport / 2)).toBeLessThan(2);
        for (let i = 1; i < boxes.controls.length; i++) {
          expect(boxes.controls[i].y).toBeGreaterThan(boxes.controls[i - 1].y + boxes.controls[i - 1].height);
          expect(Math.abs(boxes.controls[i].x - boxes.controls[0].x)).toBeLessThan(2);
          expect(Math.abs(boxes.controls[i].width - boxes.controls[0].width)).toBeLessThan(2);
        }
        await frame.locator('#old').fill('123456');
        await frame.locator('#pin').fill('654321');
        await frame.locator('#confirm').fill('654320');
        await frame.getByRole('button', { name: 'Đổi PIN', exact: true }).click();
        await expect(frame.getByRole('status')).toContainText('PIN_CONFIRM_MISMATCH');
        expect(calls.filter(c => c.path.endsWith('/bridge/change-pin'))).toHaveLength(0);
        for (const selector of ['#old', '#pin', '#confirm']) await expect(frame.locator(selector)).toHaveValue('');
        await frame.locator('#old').fill('123456');
        await frame.locator('#pin').fill('654321');
        await frame.locator('#confirm').fill('654321');
        await frame.getByRole('button', { name: 'Đổi PIN', exact: true }).click();
        await expect(frame.getByRole('status')).toContainText('Thao tác đã hoàn tất');
        expect(calls.filter(c => c.path.endsWith('/bridge/change-pin'))).toHaveLength(1);
        expect(calls.some(c => c.path.endsWith('/bridge/connect'))).toBe(false);
        for (const selector of ['#old', '#pin', '#confirm']) await expect(frame.locator(selector)).toHaveValue('');
        checks.push({ width, centered_vertical_form: true, confirmation_validation: true, inputs_cleared: true, real_card_apis_intercepted: true });
      } finally { await context.close(); }
    }
    console.log(JSON.stringify({ checks }));
  } finally { await browser.close(); }
})().catch(error => { console.error(error.message); process.exitCode = 1; });
