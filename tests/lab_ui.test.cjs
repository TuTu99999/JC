// Execute the shipped demo handlers against a minimal DOM. This does not verify browser layout.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const test = require('node:test');
const { randomUUID } = require('node:crypto');
const { execFileSync } = require('node:child_process');
const root = path.resolve(__dirname, '..');
const html = fs.readFileSync(path.join(root, 'releasepass/demo/lab.html'), 'utf8');
const source = fs.readFileSync(path.join(root, 'releasepass/demo/lab.js'), 'utf8');

class Element {
  constructor(tag = 'div') {
    Object.assign(this, { tag, value: '', textContent: '', children: [], listeners: {},
      classList: { toggle() {} }, disabled: false });
  }
  append(...items) {
    this.children.push(...items);
    if (this.tag === 'select' && !this.value) this.value = this.children[0]?.value || '';
  }
  prepend(item) { this.children.unshift(item); }
  replaceChildren() { this.children = []; if (this.tag === 'select') this.value = ''; }
  addEventListener(name, handler) { this.listeners[name] = handler; }
  dispatchEvent(event) { return this.listeners[event.type]?.(event); }
}

async function load(fetcher, launch = null) {
  const elements = new Map();
  for (const match of html.matchAll(/<([a-z]+)[^>]*\bid="([^"]+)"[^>]*>/g)) {
    const element = new Element(match[1]);
    element.value = /\bvalue="([^"]*)"/.exec(match[0])?.[1] || '';
    elements.set(match[2], element);
  }
  function descendants() {
    const values = [];
    function walk(element) { values.push(element); element.children.forEach(walk); }
    elements.forEach(walk);
    return values;
  }
  const storage = new Map();
  const context = vm.createContext({
    document: { hidden: false, getElementById(id) {
      assert(elements.has(id), `Missing demo element ${id}`); return elements.get(id);
    }, createElement: (tag) => new Element(tag), querySelectorAll: (tag) => descendants().filter((item) => item.tag === tag) },
    location: { hash: launch ? new URL(launch).hash : '', pathname: '/demo/lab.html' },
    history: { replaceState() { context.location.hash = ''; } },
    sessionStorage: { getItem: (key) => storage.get(key), setItem: (key, value) => storage.set(key, value), removeItem: (key) => storage.delete(key) },
    fetch: fetcher, URLSearchParams, AbortSignal, TextDecoder, Uint8Array, atob,
    Event: class { constructor(type) { this.type = type; } }, crypto: { randomUUID }, setInterval() {},
  });
  vm.runInContext(source, context);
  const state = vm.runInContext('state', context);
  async function settle() {
    const deadline = Date.now() + 250000;
    while (state.busy) {
      assert(Date.now() < deadline, 'Demo handler timed out');
      await new Promise((resolve) => setTimeout(resolve, 10));
    }
  }
  async function click(target) {
    const element = typeof target === 'string' ? elements.get(target) : target;
    assert(element && !element.disabled, `Demo control unavailable: ${typeof target === 'string' ? target : element?.textContent}`);
    await element.listeners.click();
    await settle();
    assert(!elements.get('message').textContent.includes('HTTP_'), elements.get('message').textContent);
  }
  const deadline = Date.now() + 30000;
  while (launch && !state.history && Date.now() < deadline) await new Promise((resolve) => setTimeout(resolve, 10));
  return { elements, state, storage, context, click, buttons: () => descendants().filter((item) => item.tag === 'button') };
}

test('demo without launcher explains startup and disables actions', async () => {
  const ui = await load(() => { throw new Error('Unexpected network call'); });
  assert(ui.elements.get('message').textContent.includes('open_lab.py'));
  for (const button of ui.buttons()) assert(button.disabled);
});

test('expired key clears the old challenge, allows normal PIN rotation, then requests a new descriptor', async () => {
  const registry = { key_status:'VALID',key_version:1,key_expires_at:Math.floor(Date.now()/1000)+86400,
    key_days_remaining:1,key_validity_days:1 };
  const config = { tokens:{approver:'fixture',developer:'fixture',auditor:'fixture',operator:'fixture',admin:'fixture'},
    pairing:'fixture-pair',pin:'123456',project_id:'p',card_id:'c',reader:'fixture',runner_id:'r',
    device:{id:'d',name:'Fixture',serial:'emulator-5554',environment_id:'e'}, users:{approver:'a'}, artifacts:[{id:'artifact',version_name:'1.0',package_name:'fixture.app',sha256:'00'.repeat(32)}] };
  const history = { requests:[],approvals:[],deployments:[] };
  const ui = await load(async (url) => {
    const pathname = new URL(url,'http://127.0.0.1:8000').pathname;
    let value;
    if (pathname === '/cards/c') value={...registry};
    else if (pathname === '/projects/p/history') value=JSON.parse(JSON.stringify(history));
    else if (pathname === '/devices/d/deployments') value={deployments:[],current_deployment_id:null};
    else if (pathname === '/connect') value={card_id:'c',retries:3};
    else if (pathname === '/storage') value={receipt_count:0,receipt_capacity:32};
    else if (pathname === '/release-requests') {
      value={id:'request',revision:1,status:'DRAFT',action:1}; history.requests=[value];
    } else if (pathname === '/release-requests/request/submit') {
      value={...history.requests[0],status:'PENDING_APPROVAL'};history.requests=[value];
    } else if (pathname === '/release-requests/request/signing-challenges') value={id:'challenge',descriptor:{key_version:registry.key_version,action:1}};
    else if (pathname === '/verify-pin') {
      Object.assign(registry,{key_status:'VALID',key_version:2});
      value={verified:true,key_rotated:true,key_version:2};
    } else if (pathname === '/profile') value={profile:{display_name:'Fixture',employee_code:'EMP',email:'a@example.test',department:'Lab'}};
    else if (pathname === '/receipts') value={total:0,receipts:[]};
    else throw new Error('Unexpected UI endpoint '+pathname);
    return { ok:true,json:async()=>value };
  }, 'http://127.0.0.1:8000/demo/lab.html#launch='+Buffer.from(JSON.stringify(config)).toString('base64url'));
  await ui.click('connect');
  await ui.click('create');
  await ui.click('challenge');
  assert(ui.state.challenge);
  registry.key_status='EXPIRED';
  await ui.click('refresh');
  assert.equal(ui.state.challenge,null);
  assert(ui.elements.get('sign').disabled);
  assert(!ui.elements.get('read-card').disabled);
  await ui.click('fill-pin');
  await ui.click('read-card');
  assert.equal(ui.state.registry.key_version,2);
  assert(ui.elements.get('events').children.some((entry)=>entry.textContent.includes('tự thay khóa')));
  await ui.click('challenge');
  assert.equal(ui.state.challenge.descriptor.key_version,2);
});

test('PIN policy expiry requires change and the shipped form renews the policy with the new PIN', async () => {
  const registry = { key_status:'VALID',key_version:1,key_expires_at:Math.floor(Date.now()/1000)+86400,
    key_days_remaining:1,key_validity_days:1,pin_validity_days:180,pin_change_required:true,
    pin_warning:true,pin_expires_at:Math.floor(Date.now()/1000)-1,pin_days_remaining:0 };
  const config = { tokens:{approver:'fixture',developer:'fixture',auditor:'fixture',operator:'fixture',admin:'fixture'},
    pairing:'fixture-pair',pin:'123456',project_id:'p',card_id:'c',reader:'fixture',runner_id:'r',
    device:{id:'d',name:'Fixture',serial:'emulator-5554',environment_id:'e'}, users:{approver:'a'}, artifacts:[{id:'artifact',version_name:'1.0',package_name:'fixture.app',sha256:'00'.repeat(32)}] };
  const requests=[];
  const ui = await load(async (url, options={}) => {
    const pathname = new URL(url,'http://127.0.0.1:8000').pathname;
    requests.push({pathname,options});
    let value;
    if (pathname === '/cards/c') value={...registry};
    else if (pathname === '/projects/p/history') value={requests:[],approvals:[],deployments:[]};
    else if (pathname === '/devices/d/deployments') value={deployments:[],current_deployment_id:null};
    else if (pathname === '/connect') value={card_id:'c',retries:3};
    else if (pathname === '/storage') value={receipt_count:0,receipt_capacity:32};
    else if (pathname === '/verify-pin') value={verified:false,pin_change_required:true};
    else if (pathname === '/cards/c/pin-policy') {
      registry.pin_validity_days=JSON.parse(options.body).pin_validity_days; value={...registry};
    } else if (pathname === '/change-pin') {
      assert.equal(JSON.parse(options.body).old_pin,'123456');
      assert.equal(JSON.parse(options.body).new_pin,'654321');
      Object.assign(registry,{pin_change_required:false,pin_warning:false,pin_days_remaining:90}); value={pin_changed:true};
    } else throw new Error('Unexpected PIN policy UI endpoint '+pathname);
    return {ok:true,json:async()=>value};
  }, 'http://127.0.0.1:8000/demo/lab.html#launch='+Buffer.from(JSON.stringify(config)).toString('base64url'));
  assert(ui.elements.get('change-pin-panel').open);
  assert(ui.elements.get('pin-lifetime').textContent.includes('Đã đến hạn'));
  await ui.click('connect');
  await ui.click('fill-pin');
  await ui.click('read-card');
  assert(ui.elements.get('message').textContent.includes('đến hạn đổi'));
  assert(!requests.some((row)=>row.pathname==='/profile'));
  ui.elements.get('pin-days').value='90';
  await ui.click('save-pin-policy');
  assert(requests.find((row)=>row.pathname.endsWith('/pin-policy')).options.headers.Authorization==='Bearer fixture');
  await ui.click('fill-pin');
  ui.elements.get('new-pin').value='123456';
  ui.elements.get('confirm-pin').value='123456';
  await ui.click('change-pin');
  assert(!requests.some((row)=>row.pathname==='/change-pin'));
  await ui.click('fill-pin');
  ui.elements.get('new-pin').value='654321';
  ui.elements.get('confirm-pin').value='654321';
  await ui.click('change-pin');
  assert.equal(ui.state.pin,'654321');
  assert(!ui.state.connected && !ui.state.registry.pin_change_required);
  assert.equal(ui.elements.get('new-pin').value,'');
  assert(![...ui.storage.values()].join('').includes('654321'));
});

test('real demo handlers: Oracle signs release, emulator installs, separate rollback and revocation', {
  skip: process.env.RELEASEPASS_NATIVE_UI !== '1', timeout: 600000,
}, async () => {
  const launch = JSON.parse(execFileSync(path.join(root, '.venv/Scripts/python.exe'),
    ['scripts/open_lab.py', '--print-launch'], { cwd: root, encoding: 'utf8' })).url;
  const ui = await load((url, options = {}) => fetch(new URL(url, 'http://127.0.0.1:8000'), {
    ...options, headers: { ...options.headers, Origin: 'http://127.0.0.1:8000' },
  }), launch);
  const checks = [];
  const message = () => ui.elements.get('message').textContent;
  const config = ui.state.config;
  assert(ui.state.history, message());
  assert(ui.state.pin, 'Demo PIN checkpoint must match current card salt');
  assert.equal(ui.context.location.hash, '');
  assert(![...ui.storage.values()].join('').includes('"pin":'));
  const v2 = config.artifacts.find((row) => String(row.version_code) === '2');
  assert(v2, 'Version 2 fixture missing');
  ui.elements.get('artifact').value = v2.id;
  async function sign() {
    await ui.click('fill-pin');
    await ui.click('sign');
    assert(!ui.state.challenge, message());
    assert.equal(ui.elements.get('pin').value, '');
  }
  async function approve() {
    await ui.click('challenge');
    assert(ui.state.challenge, message());
    assert(ui.elements.get('descriptor').textContent.includes('apk_sha256'));
    await sign();
    assert.equal(ui.state.approval.status, 'ISSUED', message());
  }
  async function install() {
    await ui.click('prepare');
    assert.equal(ui.state.job.status, 'PREPARED', message());
    const jobId = ui.state.job.id;
    // The local runner entry point is restricted to the exact Operator who prepared the job.
    for (const role of ['approver', 'auditor', 'developer']) {
      const denied = await fetch(`http://127.0.0.1:8765/deployments/${jobId}/run`, { method: 'POST',
        headers: { Origin: 'http://127.0.0.1:8000', Authorization: 'Bearer ' + config.tokens[role], 'X-Bridge-Token': config.pairing } });
      assert.equal(denied.status, 403, `Runner must reject ${role}`);
    }
    await ui.click('run');
    assert.equal(ui.state.job.status, 'SUCCEEDED', message());
    assert.equal(ui.state.approval.status, 'CONSUMED');
    return jobId;
  }
  try {
    await ui.click('connect');
    assert(ui.state.connected, message());
    await ui.click('create');
    assert.equal(ui.state.request.status, 'PENDING_APPROVAL', message());
    await approve();
    const release = await install();
    checks.push({ check: 'signed_release_v2_real_emulator', deployment_id: release });
    const rollbackRow = ui.elements.get('deployments').children.find((row) => row.children[1].textContent === '1.0'
      && row.children[2].textContent === 'SUCCEEDED' && row.children[4].children.length);
    assert(rollbackRow, 'A successful version 1 deployment must be available');
    await ui.click(rollbackRow.children[4].children[0]);
    assert.equal(ui.state.request.action, 2, message());
    await approve();
    const rollback = await install();
    checks.push({ check: 'separately_signed_rollback_v1_real_emulator', deployment_id: rollback });
    await ui.click('create');
    await approve();
    await ui.click('revoke');
    assert.equal(ui.state.challenge.descriptor.action, 3, message());
    await sign();
    assert.equal(ui.state.approval.status, 'REVOKED', message());
    assert(ui.elements.get('prepare').disabled);
    checks.push({ check: 'separately_signed_revocation_blocks_install', approval_id: ui.state.approval.id });
    await ui.click('fill-pin');
    await ui.click('read-card');
    assert(ui.elements.get('employee-code').textContent.includes('Mã nhân viên'));
    const receipts = JSON.parse(ui.elements.get('receipts').textContent);
    assert(receipts.length >= 4);
    ui.elements.get('receipt-index').value = String(receipts.at(-1).index);
    await ui.click('recover');
    assert(message().includes('Backend đã nhận biên nhận'), message());
    assert.equal(ui.state.approval.status, 'REVOKED');
    await ui.click('save-profile');
    assert(message().includes('Đã lưu'), message());
    await ui.click('sync-profile');
    assert(message().includes('Đã đồng bộ'), message());
    checks.push({ check: 'encrypted_profile_receipts_read_update_sync' });
    const logs = ui.elements.get('events').children.map((row) => row.textContent).join('\n');
    for (const secret of [ui.state.pin, config.pairing, ...Object.values(config.tokens)]) assert(!logs.includes(secret));
    fs.writeFileSync(path.join(root, 'build/reports/lab-ui-e2e.json'), JSON.stringify({ passed: true,
      tested_at: new Date().toISOString(), mode: 'shipped JavaScript handlers + minimal DOM + live HTTP/Oracle PCSC/Android Emulator',
      browser_layout_checked: false, checks }, null, 2));
  } finally {
    if (ui.state.connected) await ui.click('disconnect');
    await ui.click('logout');
  }
});
