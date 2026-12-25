/* Real browser frames against an isolated Oracle image; no production PINs. */
const { chromium, expect } = require('../web/node_modules/@playwright/test');
const http = require('node:http');
const { randomUUID } = require('node:crypto');

(async () => {
  const origin = process.argv[2], cardId = process.argv[3];
  const token = process.env.RELEASEPASS_TEST_OWNER;
  if (!token) throw new Error('Missing isolated test session');
  let parentServer;
  const candidate = http.createServer((_, response) => {
    response.setHeader('Content-Type', 'text/html; charset=utf-8');
    response.end('<!doctype html><html lang="vi"><meta charset="utf-8"><body><h1>Card connection acceptance</h1></body></html>');
  });
  await new Promise((resolve, reject) => {
    candidate.once('error', error => error.code === 'EADDRINUSE' ? resolve() : reject(error));
    candidate.listen(5173, '127.0.0.1', () => { parentServer = candidate; resolve(); });
  });
  const browser = await chromium.launch({ channel: 'msedge', headless: true });
  try {
    const page = await browser.newPage();
    await page.addInitScript(({ origin, token }) => {
      window.addEventListener('message', event => {
        if (event.origin !== origin || ![...document.querySelectorAll('iframe')].some(frame => frame.contentWindow === event.source)) return;
        const m = event.data;
        if ((m.type === 'releasepass.bridge' && m.status === 'ready') || (m.type === 'releasepass.card-session' && m.kind === 'ready')) {
          event.source.postMessage({type:'releasepass.bridge.authorize',version:1,flow:m.flow,operation_id:m.operation_id,token},origin);
        }
        if (m.type === 'releasepass.card-session' && m.kind === 'snapshot') window.cardSnapshot = m;
      });
    }, { origin, token });
    // A real loopback navigation supplies Chromium's local-network address
    // space. Vite serves this document without mounting the user's web app;
    // no temporary public files or hot-reload events are needed.
    await page.goto('http://127.0.0.1:5173/@vite/client');
    await page.evaluate(() => { document.body.innerHTML = '<h1>Card connection acceptance</h1>'; });
    const mountLifetime = () => page.evaluate(origin => {
      const lifetime = document.createElement('iframe');
      lifetime.id = 'lifetime'; lifetime.hidden = true;
      lifetime.src = origin + '/frame/session?op=' + crypto.randomUUID();
      document.body.append(lifetime);
    }, origin);
    await mountLifetime();
    const connected = async () => {
      const response = await fetch(origin + '/card-console/connection/status', {headers:{Authorization:'Bearer ' + token}});
      expect(response.ok).toBeTruthy();
      return (await response.json()).connected;
    };
    const mount = async (flow, id = cardId) => page.evaluate(({ origin, flow, id }) => {
      document.querySelector('#operation')?.remove();
      const frame = document.createElement('iframe');
      frame.id = 'operation'; frame.style.cssText = 'width:100%;height:600px';
      frame.src = `${origin}/frame/${flow}?op=${id}`;
      document.body.append(frame);
    }, { origin, flow, id });
    await mount('connect');
    let frame = page.frameLocator('#operation');
    await expect(frame.getByText('Thẻ đang kết nối.', {exact:true})).toBeVisible();
    await page.evaluate(() => document.querySelector('#operation').remove());
    await expect.poll(connected).toBe(true);
    // Reload discards the old monitor, then a fresh one reads the same owner state.
    await page.reload();
    expect(await connected()).toBe(true);
    await page.evaluate(() => { document.body.innerHTML = '<h1>Restored card connection</h1>'; });
    await mountLifetime();
    await expect.poll(() => page.evaluate(() => window.cardSnapshot?.connected)).toBe(true);
    await mount('change-pin', randomUUID());
    frame = page.frameLocator('#operation');
    await expect(frame.getByText('Thẻ đang kết nối không thuộc tài khoản này. Về Thẻ của tôi để chọn đúng thẻ.')).toBeVisible();
    await expect(frame.locator('#form')).toBeHidden();
    await mount('change-pin');
    frame = page.frameLocator('#operation');
    await expect(frame.getByLabel('PIN hiện tại', {exact:true})).toBeVisible();
    await expect(frame.getByRole('button', {name:'Kết nối thẻ',exact:true})).toHaveCount(0);
    await expect(frame.getByRole('button', {name:'Ngắt kết nối',exact:true})).toHaveCount(0);
    await expect(frame.getByText('APDU của thao tác', {exact:true})).toBeHidden();
    await frame.getByLabel('PIN hiện tại', {exact:true}).fill('123456');
    await frame.getByLabel('PIN mới · 6 chữ số', {exact:true}).fill('654321');
    await frame.getByLabel('Nhập lại PIN mới', {exact:true}).fill('654321');
    await frame.getByRole('button', {name:'Đổi PIN',exact:true}).click();
    await expect(frame.getByText('Thao tác đã hoàn tất. Kết nối thẻ vẫn được giữ.')).toBeVisible();
    expect(await connected()).toBe(true);
    await page.evaluate(() => document.querySelector('#operation').remove());
    await mount('connect');
    frame = page.frameLocator('#operation');
    await expect(frame.getByText('Thẻ đang kết nối.', {exact:true})).toBeVisible();
    await expect(frame.getByRole('button', {name:'Ngắt kết nối',exact:true})).toHaveCount(0);
    await page.evaluate(() => {
      const frame=document.querySelector('#lifetime');
      frame.contentWindow.postMessage({type:'releasepass.card-session.disconnect',version:1,flow:'session',
        operation_id:new URL(frame.src).searchParams.get('op')},new URL(frame.src).origin);
    });
    await expect.poll(connected).toBe(false);
    await mount('connect');
    frame = page.frameLocator('#operation');
    await expect(frame.getByRole('button', {name:'Kết nối thẻ',exact:true})).toHaveCount(0);
    const readers=await fetch(origin+'/card-console/bridge/readers',{headers:{Authorization:'Bearer '+token}}).then(r=>r.json());
    const reconnect=await fetch(origin+'/card-console/bridge/connect',{method:'POST',headers:{Authorization:'Bearer '+token,'Content-Type':'application/json'},body:JSON.stringify({reader:readers.result.readers[0]})});
    expect(reconnect.ok).toBeTruthy();
    await expect.poll(connected).toBe(true);
    // Logout explicitly requests release before removing the session frame.
    await page.evaluate(() => {
      const frame = document.querySelector('#lifetime');
      frame.contentWindow.postMessage({type:'releasepass.card-session.release',version:1,flow:'session',
        operation_id:new URL(frame.src).searchParams.get('op')},new URL(frame.src).origin);
    });
    await expect.poll(connected).toBe(false);
    await page.evaluate(() => document.querySelector('#lifetime').remove());
    await expect.poll(connected).toBe(false);
    console.log('Native browser: reload restoration, navigation, compact PIN, wrong-card guard, explicit disconnect and logout passed');
  } finally {
    await browser.close();
    if (parentServer) await new Promise(resolve => parentServer.close(resolve));
  }
})().catch(error => { console.error(error.message); process.exitCode = 1; });
