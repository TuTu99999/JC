'use strict';

const bridgeBase = 'http://127.0.0.1:8765';
const storageKey = 'releasepass.demo.session';
const element = (id) => document.getElementById(id);
const state = {
  token: '', pairing: '', demoPin: '', user: null, info: null, registry: null,
  connected: false, authenticated: false, busy: false, expiresAt: 0,
};

const errorMessages = {
  AUTH_REQUIRED: 'Đăng nhập để sử dụng thẻ.',
  AUTH_INVALID: 'Phiên đăng nhập đã hết hạn. Hãy đăng nhập lại.',
  LOGIN_INVALID: 'Tài khoản hoặc mật khẩu chưa đúng.',
  LOGIN_RATE_LIMITED: 'Đã thử đăng nhập nhiều lần. Hãy chờ một phút rồi thử lại.',
  BRIDGE_PAIRING_REQUIRED: 'Mã ghép nối bridge chưa đúng. Hãy đăng nhập lại với mã trong data/bridge-token.txt.',
  BACKEND_UNAVAILABLE: 'Bridge đang mất kết nối tới backend.',
  CARD_NOT_PRESENT: 'Đầu đọc chưa có thẻ. Kiểm tra Oracle Simulator đang chạy.',
  NO_CARD: 'Đầu đọc chưa có thẻ. Kiểm tra Oracle Simulator đang chạy.',
  CARD_REMOVED: 'Thẻ đã rời đầu đọc. Hãy kiểm tra Oracle Simulator và kết nối lại.',
  CARD_RESET: 'Thẻ đã được reset. Hãy kết nối và xác thực lại.',
  NOT_CONNECTED: 'Chưa có kết nối tới thẻ. Hãy kết nối lại.',
  READER_UNAVAILABLE: 'Đầu đọc chưa sẵn sàng. Kiểm tra Oracle Simulator và driver PC/SC.',
  PCSC_SERVICE_UNAVAILABLE: 'Dịch vụ thẻ thông minh của Windows chưa sẵn sàng.',
  CARD_UNRESPONSIVE: 'Thẻ chưa phản hồi. Kiểm tra Oracle Simulator đang chạy.',
  READER_NOT_FOUND: 'Đầu đọc đã thay đổi. Hãy quét lại đầu đọc.',
  READER_BUSY: 'Thẻ đang được sử dụng bởi một phiên khác. Hãy ngắt kết nối ở phiên đó trước.',
  CARD_BLOCKED: 'Thẻ đã bị khóa PIN vì hết lượt thử.',
  CARD_REVOKED: 'Thẻ đã bị thu hồi trong hệ thống.',
  PIN_CHANGE_REQUIRED: 'PIN đã đến hạn đổi. Mở demo phát hành để đổi PIN cũ sang PIN mới.',
  CARD_KEY_EXPIRED: 'Khóa thẻ đã đến hạn thay. Xác thực PIN để hệ thống tự thay khóa trong thẻ.',
  CARD_OWNER_MISMATCH: 'Thẻ này thuộc tài khoản khác. Hãy đăng nhập bằng tài khoản chủ thẻ.',
  BRIDGE_SESSION_MISMATCH: 'Phiên kết nối đã thay đổi. Hãy kết nối lại thẻ.',
  CARD_SESSION_EXPIRED: 'Phiên xác thực thẻ đã hết hạn. Hãy kết nối và nhập PIN lại.',
  CARD_AUTH_REQUIRED: 'Phiên xác thực thẻ đã hết hiệu lực. Hãy kết nối và nhập PIN lại.',
  PIN_REQUIRED: 'Cần xác thực PIN trên thẻ.',
  PIN_FORMAT_INVALID: 'PIN phải gồm từ 6 đến 12 chữ số.',
  CARD_STATE_INVALID: 'Thẻ chưa sẵn sàng cho thao tác này.',
  APPLET_PROTOCOL_MISMATCH: 'Applet trên thẻ chưa khớp với ReleasePass.',
  FORBIDDEN: 'Tài khoản hiện tại chưa có quyền thực hiện thao tác này.',
  ORIGIN_FORBIDDEN: 'Mở demo bằng địa chỉ http://127.0.0.1:8000/demo/ để ghép nối bridge.',
};

function messageFor(error) {
  if (error.code === 'PIN_INVALID') {
    return `PIN chưa đúng. Thẻ còn ${error.retries ?? '—'} lần thử.`;
  }
  return errorMessages[error.code] || error.message || 'Thao tác chưa thành công.';
}

function notice(message, isError = false) {
  element('notice').textContent = message;
  element('notice').classList.toggle('error', isError);
  element('notice').hidden = !message;
}

function log(message, isError = false) {
  const list = element('activity');
  list.querySelector('.empty-activity')?.remove();
  const item = document.createElement('li');
  const dot = document.createElement('span');
  dot.className = `event-dot${isError ? ' error' : ''}`;
  dot.setAttribute('aria-hidden', 'true');
  const text = document.createElement('span');
  text.className = `event-text${isError ? ' error' : ''}`;
  text.textContent = message;
  const time = document.createElement('time');
  time.className = 'event-time';
  time.dateTime = new Date().toISOString();
  time.textContent = new Date().toLocaleTimeString('vi-VN');
  item.append(dot, text, time);
  list.prepend(item);
  while (list.children.length > 30) list.lastElementChild.remove();
}

async function request(base, path, options = {}) {
  const headers = { ...options.headers };
  if (state.token) headers.Authorization = `Bearer ${state.token}`;
  if (base === bridgeBase) headers['X-Bridge-Token'] = state.pairing;
  if (options.body) headers['Content-Type'] = 'application/json';
  let response;
  try {
    response = await fetch(base + path, {
      ...options, headers, cache: 'no-store', signal: AbortSignal.timeout(15000),
    });
  } catch {
    throw new Error(base === bridgeBase
      ? 'Chưa liên lạc được bridge ở cổng 8765. Kiểm tra dịch vụ đang chạy.'
      : 'Chưa liên lạc được backend ở cổng 8000. Kiểm tra dịch vụ đang chạy.');
  }
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    const error = new Error(`Yêu cầu thất bại (HTTP ${response.status}).`);
    Object.assign(error, body.detail || {});
    throw error;
  }
  return body;
}

const api = (path, options) => request('', path, options);
const bridge = (path, options) => request(bridgeBase, path, options);
const post = (body) => ({ method: 'POST', ...(body ? { body: JSON.stringify(body) } : {}) });

function rememberSession() {
  try {
    if (state.token) {
      sessionStorage.setItem(storageKey, JSON.stringify({
        token: state.token, pairing: state.pairing, expiresAt: state.expiresAt,
      }));
    } else {
      sessionStorage.removeItem(storageKey);
    }
  } catch {
    // A tab can still work when browser storage is disabled.
  }
}

function clearConnection() {
  state.connected = false;
  state.authenticated = false;
  state.info = null;
  state.registry = null;
  state.expiresAt = 0;
  element('pin').value = '';
  element('profile-values').replaceChildren();
  element('receipt-values').replaceChildren();
  element('pin').type = 'password';
  element('show-pin').textContent = 'Hiện';
  element('show-pin').setAttribute('aria-label', 'Hiện mã PIN');
}

function clearLogin() {
  clearConnection();
  state.token = '';
  state.pairing = '';
  state.demoPin = '';
  state.user = null;
  rememberSession();
}

function render() {
  const info = state.info;
  const blocked = info?.personalized && info.retries === 0;
  const ownCard = info?.personalized && info.user_id === state.user?.id;
  const verified = state.authenticated && info?.verified;
  const canVerify = state.connected && ownCard && !blocked && !verified && !state.busy
    && state.registry?.status !== 'REVOKED';
  const ownerName = ownCard ? state.user.username : 'Chủ thẻ khác';
  const connectionLabel = blocked ? 'Đã khóa PIN' : verified ? 'Đã xác thực'
    : state.connected ? 'Đã kết nối' : 'Chưa kết nối';
  const badge = element('connection-badge');
  badge.textContent = connectionLabel;
  badge.className = `badge ${blocked ? 'blocked' : verified ? 'verified' : state.connected ? 'connected' : 'neutral'}`;
  element('card-health').textContent = connectionLabel;
  element('card-dot').className = `status-dot ${blocked ? 'offline' : state.connected ? '' : 'pending'}`;
  element('smart-card').classList.toggle('active', state.connected);
  element('card-led').classList.toggle('on', state.connected);
  element('reader-light').classList.toggle('on', state.connected);
  element('card-owner').textContent = info?.personalized ? ownerName : state.connected ? 'Thẻ chưa được cấp' : 'Chờ đọc thẻ';
  element('card-short-id').textContent = info?.card_id
    ? info.card_id.toUpperCase().slice(-19) : '••••   ••••   ••••   ••••';
  element('account-name').textContent = state.user ? `${state.user.username} · Đăng xuất` : 'Đăng nhập';
  element('avatar').textContent = state.user ? state.user.username.slice(0, 2).toUpperCase() : '?';
  element('account-button').classList.toggle('authenticated', Boolean(state.user));
  element('account-button').disabled = state.busy;
  element('reader').disabled = !state.user || state.busy || state.connected;
  element('scan-readers').disabled = !state.user || state.busy || state.connected;
  const connect = element('connect-button');
  connect.disabled = !state.user || state.busy || (!state.connected && !element('reader').value);
  connect.className = `button full ${state.connected ? 'disconnect' : 'primary'}`;
  connect.textContent = state.busy ? 'Đang xử lý…' : state.connected ? 'Ngắt kết nối thẻ' : 'Kết nối thẻ →';
  element('pin').disabled = !canVerify;
  element('show-pin').disabled = !canVerify;
  element('demo-pin').hidden = !state.demoPin;
  element('demo-pin').disabled = !canVerify;
  element('verify-button').disabled = !canVerify;
  element('refresh-card').disabled = !state.connected || state.busy;
  element('read-protected').disabled = !verified || state.busy;
  element('retries').textContent = info?.personalized ? `${info.retries} / 3` : '— / 3';
  element('retries').classList.toggle('danger', Boolean(info?.personalized && info.retries < 2));
  element('pin-description').textContent = verified ? 'Chữ ký từ thẻ đã được backend xác minh.'
    : blocked ? 'Thẻ đã hết lượt thử PIN.'
    : !state.connected ? 'Kết nối thẻ để nhập mã PIN.'
    : !info.personalized ? 'Cần cấp thẻ qua quy trình quản trị.'
    : !ownCard ? 'Đăng nhập bằng tài khoản chủ thẻ để xác thực.'
    : 'PIN được gửi tới applet qua bridge cục bộ.';
  element('verified-panel').hidden = !verified;
  element('info-owner').textContent = info?.personalized ? ownerName : '—';
  element('info-card-id').textContent = info?.card_id || '—';
  element('info-user-id').textContent = info?.user_id || '—';
  element('info-registry').textContent = state.registry?.key_status === 'EXPIRED' ? 'ACTIVE · Khóa đã hết hạn'
    : state.registry?.status === 'ACTIVE' ? 'ACTIVE · Đang hiệu lực'
    : state.registry?.status === 'REVOKED' ? 'REVOKED · Đã thu hồi'
    : info?.personalized ? 'Chưa đọc được từ backend' : state.connected ? 'Chưa cá nhân hóa' : '—';
  element('info-key').textContent = info?.personalized ? `v${info.key_version} · ECDSA P-256` : '—';
  element('info-pin-expiry').textContent = state.registry?.pin_expires_at ?
    `${new Date(state.registry.pin_expires_at * 1000).toLocaleString('vi-VN')} · ` +
    (state.registry.pin_change_required ? 'Đã đến hạn đổi PIN' : `Còn ${state.registry.pin_days_remaining} ngày`) : '—';
  element('info-key-expiry').textContent = state.registry?.key_expires_at ?
    `${new Date(state.registry.key_expires_at * 1000).toLocaleString('vi-VN')} · ` +
    (state.registry.key_status === 'EXPIRED' ? 'Đã hết hạn, nhập PIN để tự thay khóa' :
      state.registry.key_warning ? `Sắp đến hạn thay, còn ${state.registry.key_days_remaining} ngày` : 'Đang hiệu lực') : '—';
  element('info-protocol').textContent = info ? `ReleasePass APDU v${info.protocol_version}` : '—';
  element('info-fingerprint').textContent = state.registry?.fingerprint || '—';
  renderCountdown();
}

function renderCountdown() {
  if (!state.authenticated) return;
  const remaining = Math.max(0, Math.ceil(state.expiresAt - Date.now() / 1000));
  element('session-time').textContent = `Phiên xác thực còn ${Math.floor(remaining / 60)} phút ${remaining % 60} giây.`;
}

async function runAction(action) {
  if (state.busy) return;
  state.busy = true;
  render();
  try {
    await action();
  } catch (error) {
    if (['AUTH_INVALID', 'AUTH_REQUIRED'].includes(error.code)) clearLogin();
    notice(messageFor(error), true);
    log(messageFor(error), true);
  } finally {
    state.busy = false;
    render();
  }
}

async function scanReaders() {
  const result = await bridge('/readers');
  const select = element('reader');
  const previous = select.value;
  select.replaceChildren();
  for (const name of result.readers) {
    const option = document.createElement('option');
    option.value = name;
    option.textContent = name;
    select.append(option);
  }
  if (!result.readers.length) {
    select.append(new Option('Chưa tìm thấy đầu đọc', ''));
    notice('Windows chưa cung cấp đầu đọc PC/SC. Kiểm tra driver và Oracle Simulator.', true);
  } else {
    select.value = result.readers.includes(previous) ? previous
      : result.readers.find((name) => name.includes('Oracle')) || result.readers[0];
  }
  log(`Tìm thấy ${result.readers.length} đầu đọc PC/SC.`);
}

async function loadRegistry() {
  state.registry = null;
  if (state.info?.personalized && state.info.user_id === state.user.id) {
    state.registry = await api(`/cards/${state.info.card_id}`);
  }
}

async function connectCard() {
  state.info = await bridge('/connect', post({ reader: element('reader').value }));
  state.connected = true;
  state.authenticated = false;
  log('Đã chọn applet ReleasePass qua Windows PC/SC.');
  await loadRegistry();
  notice('Đã kết nối thẻ. Bạn có thể nhập PIN để xác thực danh tính.');
}

async function refreshCard(silent = false) {
  try {
    const info = await bridge('/session');
    state.info = info;
    state.connected = true;
    state.authenticated = Boolean(info.backend_authenticated && info.verified);
    if (!state.authenticated) state.expiresAt = 0;
    await loadRegistry();
    if (!silent) log('Đã đọc lại trạng thái và thông tin thẻ.');
  } catch (error) {
    clearConnection();
    throw error;
  }
}

async function authenticatePin() {
  const pin = element('pin').value;
  element('pin').value = '';
  if (!/^[0-9]{6,12}$/.test(pin)) throw Object.assign(new Error(), { code: 'PIN_FORMAT_INVALID' });
  state.authenticated = false;
  state.expiresAt = 0;
  try {
    const result = await bridge('/verify-pin', post({ pin }));
    if (result.pin_change_required) {
      await refreshCard(true);
      notice('PIN đã đúng và đến hạn đổi. Mở demo phát hành rồi dùng phần Đổi PIN để tiếp tục.', true);
      log('Chủ thẻ cần đổi PIN theo chu kỳ đã cấu hình.');
      return;
    }
    state.expiresAt = result.expires_at;
    await refreshCard(true);
    rememberSession();
    log('Xác thực PIN thành công. Backend đã xác minh chữ ký ECDSA từ thẻ.');
    notice('Danh tính hợp lệ. Phiên thẻ đã được xác thực với backend.');
  } catch (error) {
    if (error.code === 'PIN_INVALID' || error.code === 'CARD_BLOCKED') {
      if (state.info) {
        state.info.verified = false;
        state.info.retries = error.retries ?? 0;
      }
    } else {
      // A failed proof or transport operation can close the bridge session.
      clearConnection();
    }
    throw error;
  }
}

async function disconnectCard() {
  await bridge('/disconnect', post());
  clearConnection();
  log('Đã ngắt kết nối. Applet đã được reset.');
  notice('Đã kết thúc kết nối thẻ.');
}

async function checkHealth() {
  for (const [name, base] of [['backend', ''], ['bridge', bridgeBase]]) {
    let healthy = false;
    try {
      const response = await fetch(`${base}/health`, { cache: 'no-store', signal: AbortSignal.timeout(3000) });
      healthy = response.ok && (await response.json()).status === 'ok';
    } catch { /* The status indicator reflects an unreachable service. */ }
    element(`${name}-health`).textContent = healthy ? 'Sẵn sàng' : 'Mất kết nối';
    element(`${name}-dot`).className = `status-dot${healthy ? '' : ' offline'}`;
  }
}

element('scan-readers').addEventListener('click', () => runAction(scanReaders));
element('reader').addEventListener('change', render);
element('connect-button').addEventListener('click', () => runAction(state.connected ? disconnectCard : connectCard));
element('refresh-card').addEventListener('click', () => runAction(() => refreshCard()));
element('read-protected').addEventListener('click', () => runAction(async () => {
  const profile = (await bridge('/profile')).profile;
  const storage = await bridge('/storage');
  const receipts = await bridge('/receipts?offset=0&limit=32');
  const list = element('profile-values');
  list.replaceChildren();
  const fields = [['Họ tên', 'display_name'], ['Mã nhân viên', 'employee_code'],
    ['Email', 'email'], ['Đơn vị', 'department']];
  for (const [label, key] of fields) {
    const row = document.createElement('div');
    const term = document.createElement('dt');
    const value = document.createElement('dd');
    term.textContent = label;
    value.textContent = profile[key] || '—';
    row.append(term, value);
    list.append(row);
  }
  const container = element('receipt-values');
  container.replaceChildren();
  const heading = document.createElement('p');
  heading.textContent = `${storage.receipt_count} / ${storage.receipt_capacity} biên nhận · PBKDF2 ${storage.iterations.toLocaleString('vi-VN')} vòng`;
  container.append(heading);
  const actions = { 1: 'PHÁT HÀNH', 2: 'ROLLBACK', 3: 'HỦY DUYỆT' };
  for (const receipt of receipts.receipts) {
    const item = document.createElement('div');
    const title = document.createElement('strong');
    const metadata = document.createElement('p');
    const digest = document.createElement('code');
    title.textContent = `#${receipt.sign_counter} · ${actions[receipt.descriptor.action] || 'QUYẾT ĐỊNH'} · ${receipt.descriptor.version_name}`;
    metadata.textContent = receipt.descriptor.package_name;
    digest.textContent = receipt.descriptor.apk_sha256;
    item.append(title, metadata, digest);
    container.append(item);
  }
  log('Đã đọc hồ sơ và biên nhận mã hóa từ applet.');
  notice('Đã đọc dữ liệu được bảo vệ. Trạng thái hiệu lực của lượt duyệt được đối chiếu tại backend.');
}));
element('pin-form').addEventListener('submit', (event) => {
  event.preventDefault();
  runAction(authenticatePin);
});
element('demo-pin').addEventListener('click', () => {
  element('pin').value = state.demoPin;
  element('pin').focus();
});
element('show-pin').addEventListener('click', () => {
  const show = element('pin').type === 'password';
  element('pin').type = show ? 'text' : 'password';
  element('show-pin').textContent = show ? 'Ẩn' : 'Hiện';
  element('show-pin').setAttribute('aria-label', show ? 'Ẩn mã PIN' : 'Hiện mã PIN');
});
element('account-button').addEventListener('click', () => {
  if (!state.user) {
    element('login-dialog').showModal();
    return;
  }
  runAction(async () => {
    if (state.connected) await disconnectCard();
    await api('/auth/logout', post());
    clearLogin();
    log('Đã đăng xuất tài khoản.');
    notice('Đã đăng xuất.');
  });
});
element('close-login').addEventListener('click', () => element('login-dialog').close());
element('login-form').addEventListener('submit', async (event) => {
  event.preventDefault();
  const submit = element('login-submit');
  if (submit.disabled) return;
  submit.disabled = true;
  element('login-error').textContent = '';
  try {
    const pairing = element('pairing').value.trim();
    const result = await api('/auth/login', post({
      username: element('username').value.trim(), password: element('password').value,
    }));
    state.token = result.access_token;
    state.pairing = pairing;
    state.user = await api('/me');
    rememberSession();
    element('login-dialog').close();
    log(`Đã đăng nhập tài khoản ${state.user.username}.`);
    await runAction(scanReaders);
  } catch (error) {
    clearLogin();
    element('login-error').textContent = messageFor(error);
  } finally {
    element('password').value = '';
    element('pairing').value = '';
    submit.disabled = false;
    render();
  }
});

// Refreshing the same tab reuses its login. PIN values stay in memory only.
async function initialize() {
  const fragment = new URLSearchParams(location.hash.slice(1));
  let saved = {};
  try { saved = JSON.parse(sessionStorage.getItem(storageKey) || '{}'); } catch { /* Start a fresh tab. */ }
  state.token = fragment.get('token') || saved.token || '';
  state.pairing = fragment.get('pairing') || saved.pairing || '';
  state.demoPin = fragment.get('pin') || '';
  state.expiresAt = state.token === saved.token ? saved.expiresAt || 0 : 0;
  if (location.hash) history.replaceState(null, '', location.pathname + location.search);
  render();
  checkHealth();
  if (!state.token || !state.pairing) {
    notice('Đăng nhập ở góc phải, hoặc chạy scripts/open_demo.py để mở bằng tài khoản demo.');
    return;
  }
  await runAction(async () => {
    state.user = await api('/me');
    rememberSession();
    log(`Đã đăng nhập tài khoản ${state.user.username}.`);
    await scanReaders();
    try {
      await refreshCard(true);
      notice('Đã khôi phục kết nối của tab này.');
    } catch (error) {
      if (error.code !== 'BRIDGE_SESSION_MISMATCH') throw error;
      if (element('reader').value) await connectCard();
    }
  });
}

setInterval(checkHealth, 10000);
setInterval(renderCountdown, 1000);
setInterval(() => {
  if (state.connected && !state.busy && !document.hidden) runAction(() => refreshCard(true));
}, 10000);
initialize();
