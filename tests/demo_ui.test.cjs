// Exercise the shipped UI handlers with a small DOM fixture. Layout requires browser QA.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

const root = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(root, 'releasepass/demo/app.js'), 'utf8');
const html = fs.readFileSync(path.join(root, 'releasepass/demo/index.html'), 'utf8');

class Element {
  constructor(tag = 'div') {
    this.tag = tag;
    this.value = '';
    this.children = [];
    this.listeners = {};
    this.attributes = {};
    this.classList = { toggle() {} };
  }
  addEventListener(name, handler) { this.listeners[name] = handler; }
  setAttribute(name, value) { this.attributes[name] = value; }
  append(...items) {
    this.children.push(...items);
    for (const item of items) item.parent = this;
    if (this.tag === 'select' && !this.value) this.value = this.children[0]?.value || '';
  }
  prepend(item) { this.children.unshift(item); item.parent = this; }
  replaceChildren() { this.children = []; this.value = ''; }
  remove() { this.parent.children.splice(this.parent.children.indexOf(this), 1); }
  querySelector() { return null; }
  get lastElementChild() { return this.children.at(-1); }
  focus() {}
  showModal() { this.open = true; }
  close() { this.open = false; }
}

async function loadUI(fetch, fragment = '', storage = new Map()) {
  const elements = new Map();
  for (const match of html.matchAll(/<([a-z]+)[^>]*\bid="([^"]+)"/g)) {
    elements.set(match[2], new Element(match[1]));
  }
  const context = vm.createContext({
    document: {
      hidden: false, getElementById: (id) => {
        assert(elements.has(id), `Missing HTML element ${id}`);
        return elements.get(id);
      }, createElement: (tag) => new Element(tag),
    },
    location: { hash: fragment, pathname: '/demo/', search: '' },
    history: { replaceState: (_, __, url) => { context.location.hash = ''; context.location.pathname = url; } },
    sessionStorage: {
      getItem: (key) => storage.get(key), setItem: (key, value) => storage.set(key, value),
      removeItem: (key) => storage.delete(key),
    },
    Option: function (text, value) { const option = new Element('option'); option.textContent = text; option.value = value; return option; },
    fetch, URLSearchParams, AbortSignal, setInterval() {},
  });
  await vm.runInContext(source, context);
  return {
    elements, storage, context, state: vm.runInContext('state', context),
    async fire(id, event = 'click') {
      await elements.get(id).listeners[event]({ preventDefault() {} });
      const deadline = Date.now() + 20000;
      while (vm.runInContext('state.busy', context)) {
        assert(Date.now() < deadline, 'UI operation timed out');
        await new Promise((resolve) => setTimeout(resolve, 5));
      }
    },
  };
}

function mockServices() {
  const user = { id: 'user-1', username: 'approver' };
  const info = {
    personalized: true, card_id: 'card-1', user_id: user.id,
    retries: 3, verified: false, key_version: 2, protocol_version: 1,
  };
  let connected = false;
  let authenticated = false;
  const registry = { status: 'ACTIVE', fingerprint: 'f'.repeat(64), key_status: 'VALID',
    key_expires_at: Math.floor(Date.now() / 1000) + 365 * 86400, key_days_remaining: 365, key_warning: false };
  const calls = [];
  const fetch = async (url, options = {}) => {
    calls.push({ url, options });
    const pathname = new URL(url, 'http://127.0.0.1:8000').pathname;
    const body = JSON.parse(options.body || '{}');
    let value;
    let status = 200;
    switch (pathname) {
      case '/health': value = { status: 'ok' }; break;
      case '/me': value = user; break;
      case '/auth/login': value = { access_token: 'test-token' }; break;
      case '/auth/logout': value = { status: 'logged_out' }; break;
      case '/readers': value = { readers: ['Oracle Java Card PCSC Reader 0'] }; break;
      case '/cards/card-1': value = registry; break;
      case '/connect': connected = true; value = { ...info }; break;
      case '/disconnect': connected = false; authenticated = false; info.verified = false; value = {}; break;
      case '/session':
        value = connected ? { ...info, backend_authenticated: authenticated }
          : { detail: { code: 'BRIDGE_SESSION_MISMATCH' } };
        status = connected ? 200 : 403;
        break;
      case '/verify-pin':
        if (body.pin === '123456') {
          authenticated = true; info.verified = true; info.retries = 3;
          value = { verified: true, expires_at: Math.floor(Date.now() / 1000) + 300 };
        } else {
          info.retries--; info.verified = false; authenticated = false;
          value = { detail: { code: 'PIN_INVALID', retries: info.retries } }; status = 400;
        }
        break;
      default: throw new Error(`Unexpected UI endpoint ${pathname}`);
    }
    return { ok: status < 400, status, json: async () => value };
  };
  return { fetch, calls, registry };
}

const launch = '#token=test-token&pairing=test-pairing&pin=123456';

test('key expiry is visible and still permits PIN authentication for automatic rotation', async () => {
  const server = mockServices();
  Object.assign(server.registry, { key_status: 'EXPIRING', key_warning: true, key_days_remaining: 20 });
  const ui = await loadUI(server.fetch, launch);
  assert(ui.elements.get('info-key-expiry').textContent.includes('còn 20 ngày'));
  assert(!ui.elements.get('verify-button').disabled);
  Object.assign(server.registry, { key_status: 'EXPIRED', key_days_remaining: 0 });
  await ui.fire('refresh-card');
  assert(ui.elements.get('info-key-expiry').textContent.includes('Đã hết hạn'));
  assert(!ui.elements.get('verify-button').disabled);
  assert(!ui.elements.get('pin').disabled);
});

test('launcher connects and PIN proof updates the visible UI without logging secrets', async () => {
  const server = mockServices();
  const ui = await loadUI(server.fetch, launch);
  assert(ui.state.connected);
  assert.equal(ui.context.location.hash, '');
  assert.equal(ui.elements.get('info-card-id').textContent, 'card-1');
  await ui.fire('demo-pin');
  await ui.fire('pin-form', 'submit');
  assert(ui.state.authenticated);
  assert.equal(ui.elements.get('connection-badge').textContent, 'Đã xác thực');
  assert.equal(ui.elements.get('pin').value, '');
  assert(![...ui.storage.values()].join('').includes('123456'));
  const log = ui.elements.get('activity').children.map((entry) => entry.children[1].textContent).join(' ');
  for (const secret of ['123456', 'test-token', 'test-pairing']) assert(!log.includes(secret));
  const pinCalls = server.calls.filter((call) => call.options.body?.includes('123456'));
  assert.equal(pinCalls.length, 1);
  assert.equal(pinCalls[0].url, 'http://127.0.0.1:8765/verify-pin');

  const reloaded = await loadUI(server.fetch, '', ui.storage);
  assert(reloaded.state.authenticated);
  assert(reloaded.state.expiresAt > Date.now() / 1000);
  assert(reloaded.elements.get('demo-pin').hidden);
  await ui.fire('connect-button');
  assert(!ui.state.connected);
  assert.equal(ui.elements.get('info-card-id').textContent, '—');
  await ui.fire('connect-button');
  assert(ui.state.connected && !ui.state.authenticated);
  await ui.fire('account-button');
  assert(!ui.state.token);
  assert.equal(ui.storage.size, 0);
});

test('wrong PIN updates retries once and valid PIN restores authentication', async () => {
  const server = mockServices();
  const ui = await loadUI(server.fetch, launch);
  ui.elements.get('pin').value = '000000';
  await ui.fire('pin-form', 'submit');
  assert.equal(ui.elements.get('retries').textContent, '2 / 3');
  assert.equal(server.calls.filter((call) => call.url.endsWith('/verify-pin')).length, 1);
  assert(!ui.state.authenticated);
  assert(ui.elements.get('notice').textContent.includes('còn 2 lần'));
  await ui.fire('demo-pin');
  await ui.fire('pin-form', 'submit');
  assert(ui.state.authenticated);
  assert.equal(ui.elements.get('retries').textContent, '3 / 3');
});

test('manual login and transport failure clear stale connected state', async () => {
  const server = mockServices();
  let offline = false;
  const ui = await loadUI((url, options) => {
    if (offline && url.endsWith('/session')) throw new Error('offline');
    return server.fetch(url, options);
  });
  assert(ui.elements.get('connect-button').disabled);
  await ui.fire('account-button');
  assert(ui.elements.get('login-dialog').open);
  ui.elements.get('username').value = 'approver';
  ui.elements.get('password').value = 'demo-password';
  ui.elements.get('pairing').value = 'test-pairing';
  await ui.fire('login-form', 'submit');
  await ui.fire('connect-button');
  assert(ui.state.connected);
  offline = true;
  await ui.fire('refresh-card');
  assert(!ui.state.connected);
  assert(ui.elements.get('pin').disabled);
  assert.equal(ui.elements.get('info-card-id').textContent, '—');
});

test('native Oracle UI handler flow through live backend and Windows PC/SC', {
  skip: process.env.RELEASEPASS_NATIVE_UI !== '1',
}, async () => {
  const credentials = JSON.parse(fs.readFileSync(path.join(root, 'data/demo-credentials.json')));
  const card = JSON.parse(fs.readFileSync(path.join(root, 'data/demo-card.json')));
  const pairing = fs.readFileSync(path.join(root, 'data/bridge-token.txt'), 'utf8').trim();
  const login = await fetch('http://127.0.0.1:8000/auth/login', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username: 'approver', password: credentials.accounts.approver.password }),
  });
  assert(login.ok, 'Local demo login failed');
  const token = (await login.json()).access_token;
  const headers = { Authorization: 'Bearer ' + token, 'X-Bridge-Token': pairing };
  let ui;
  try {
    ui = await loadUI((url, options = {}) => fetch(new URL(url, 'http://127.0.0.1:8000'), {
      ...options, headers: { ...options.headers, Origin: 'http://127.0.0.1:8000' },
    }), '#' + new URLSearchParams({ token, pairing, pin: card.pin }));
    assert(ui.state.connected, ui.elements.get('notice').textContent);
    assert.equal(ui.elements.get('info-card-id').textContent, card.card_id);
    // Reproduce the human delay that exposed a Windows transaction idle reset.
    await new Promise((resolve) => setTimeout(resolve, 6500));
    await ui.fire('demo-pin');
    await ui.fire('pin-form', 'submit');
    assert(ui.state.authenticated, ui.elements.get('notice').textContent);
    assert.equal(ui.elements.get('connection-badge').textContent, 'Đã xác thực');
    assert.equal(ui.elements.get('retries').textContent, '3 / 3');
    await ui.fire('read-protected');
    assert(ui.elements.get('profile-values').children.length === 4);
    assert(ui.elements.get('receipt-values').children.length >= 1);
    assert(ui.elements.get('receipt-values').children[0].textContent.includes('biên nhận'));
    await new Promise((resolve) => setTimeout(resolve, 6500));
    await ui.fire('refresh-card');
    assert(ui.state.authenticated, ui.elements.get('notice').textContent);
    await ui.fire('connect-button');
    assert(!ui.state.connected);
    await ui.fire('connect-button');
    assert(ui.state.connected && !ui.state.authenticated);
    await ui.fire('account-button');
    assert(!ui.state.token);
  } finally {
    if (ui?.state.connected) {
      await fetch('http://127.0.0.1:8765/disconnect', { method: 'POST', headers });
    }
    await fetch('http://127.0.0.1:8000/auth/logout', { method: 'POST', headers });
  }
});
