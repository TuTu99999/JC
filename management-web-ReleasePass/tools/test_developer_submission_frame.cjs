/* Browser + actual PIN-gated Java Card proof, using only isolated test fixtures. */
const { chromium, expect } = require('../web/node_modules/@playwright/test');
let input = '';
process.stdin.on('data', chunk => { input += chunk });
process.stdin.on('end', async () => {
  const config = JSON.parse(input);
  const browser = await chromium.launch({ channel: 'msedge', headless: true });
  try {
    const page = await browser.newPage({ viewport: { width: 390, height: 900 } });
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    await page.goto('http://127.0.0.1:5173/login');
    await page.setContent('<main style="max-width:100%;padding:12px"><iframe id="card" style="width:100%;height:350px;border:0"></iframe></main>');
    await page.evaluate(({ origin, operation, token }) => {
      const frame = document.querySelector('#card');
      window.submissionEvents = [];
      window.addEventListener('message', event => {
        const data = event.data;
        if (event.source !== frame.contentWindow || event.origin !== origin || data?.operation_id !== operation) return;
        window.submissionEvents.push(data);
        if (data.status === 'ready') frame.contentWindow.postMessage({ type: 'releasepass.bridge.authorize', version: 1, flow: 'submit-release', operation_id: operation, token }, origin);
        if (data.type === 'releasepass.bridge.resize') frame.style.height = data.height + 'px';
      });
      frame.src = origin + '/frame/submit-release?op=' + operation + '&presentation=compact';
    }, config);
    const frame = page.frameLocator('#card');
    const pin = frame.locator('#pin');
    const submit = frame.getByRole('button', { name: 'Ký xác nhận và gửi duyệt', exact: true });
    await expect(submit).toBeEnabled();
    await expect(frame.locator('.reader-section')).toBeHidden();
    await expect(frame.getByRole('button', { name: 'Từ chối', exact: true })).toBeHidden();
    await pin.fill('12'); await submit.click();
    await expect(frame.getByRole('status')).toHaveText('PIN phải gồm đúng 6 chữ số.');
    await expect(submit).toBeEnabled();
    await pin.fill('654321'); await submit.click();
    await expect(frame.getByRole('status')).toHaveText('PIN không đúng. Còn 2 lần thử.');
    await expect(pin).toHaveValue('');
    await pin.fill('123456'); await submit.click();
    await expect.poll(() => page.evaluate(() => window.submissionEvents.some(event => event.status === 'completed'))).toBe(true);
    await expect(submit).toBeDisabled();
    await expect(pin).toHaveValue('');
    const messages = await page.evaluate(() => JSON.stringify(window.submissionEvents));
    expect(messages).not.toContain('654321'); expect(messages).not.toContain('123456');
    expect(errors).toEqual([]);
    const overflow = await frame.locator('body').evaluate(element => element.scrollWidth > element.clientWidth);
    expect(overflow).toBe(false);
    console.log('Native Developer submission frame passed; PIN stayed local.');
  } finally { await browser.close() }
}).on('error', error => { console.error(error.message); process.exitCode = 1 });
process.on('unhandledRejection', error => { console.error(error.message); process.exitCode = 1 });
