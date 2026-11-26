'use strict';

const el = (id) => document.getElementById(id);
const bridgeBase = 'http://127.0.0.1:8765';
const actions = { 1: 'RELEASE', 2: 'ROLLBACK', 3: 'REVOKE_APPROVAL' };
const state = { config: null, pin: '', connected: false, busy: false, request: null,
  approval: null, challenge: null, job: null, history: null, current: null, registry: null };

function message(text, error = false) {
  el('message').textContent = text;
  el('message').classList.toggle('error', error);
}

function event(text) {
  const item = document.createElement('li');
  item.textContent = `${new Date().toLocaleTimeString('vi-VN')} · ${text}`;
  el('events').prepend(item);
}

function errorText(error) {
  const messages = {
    READER_BUSY: 'Đầu đọc đang có phiên khác. Ngắt thẻ ở màn hình thẻ hoặc Swagger trước.',
    BRIDGE_SESSION_MISMATCH: 'Phiên thẻ đã đổi. Bấm Kết nối thẻ Oracle để mở lại.',
    CARD_SESSION_EXPIRED: 'Phiên thẻ đã hết hạn. Kết nối và nhập lại PIN.',
    CARD_RESET: 'Thẻ vừa reset. Kết nối và nhập lại PIN.',
    CARD_AUTH_REQUIRED: 'Nhập PIN và bấm Xác thực PIN và đọc hồ sơ trước.',
    CARD_REVOKED: 'Thẻ đã bị thu hồi.',
    CARD_KEY_EXPIRED: 'Khóa thẻ đã đến hạn thay. Điền PIN rồi bấm Xác thực PIN và đọc hồ sơ để tự thay khóa.',
    CARD_BLOCKED: 'Thẻ đã khóa do hết lượt PIN.',
    PIN_REUSED: 'PIN mới trùng PIN hiện tại hoặc PIN của lần đổi gần nhất. Hãy chọn PIN khác.',
    PIN_CHANGE_REQUIRED: 'PIN đã đến hạn đổi. Điền PIN cũ và PIN mới trong phần Đổi PIN để tiếp tục.',
    PIN_CHANGED_SYNC_REQUIRED: 'Thẻ đã đổi PIN. Kết nối lại và xác thực bằng PIN mới để đồng bộ với backend.',
    AUTH_INVALID: 'Phiên demo đã hết hạn. Mở lại bằng scripts/open_lab.py.',
    STORAGE_FULL: 'Thẻ đang đầy; cần lưu đủ biên nhận lên backend trước khi giải phóng. Lịch sử trên thẻ được giữ nguyên nếu chưa lưu thành công.',
    CARD_REVOKED_ON_CARD: 'Thẻ đã ghi nhận thu hồi và tự khóa các thao tác được bảo vệ.',
    RUNNER_UNAVAILABLE: 'Chưa chạy được runner. Kiểm tra Emulator và dịch vụ cục bộ.',
    EMULATOR_UNAVAILABLE: 'Android Emulator chưa sẵn sàng.',
    EMULATOR_BOOTING: 'Android Emulator đang khởi động. Chờ rồi thử lại.',
    DEVICE_BUSY: 'Thiết bị đang có job giữ khóa. Xem trạng thái job trước khi tiếp tục.',
    VERSION_CONFLICT: 'Phiên bản hoặc deployment nền đã thay đổi. Đọc lại lịch sử để kiểm tra.',
    APPROVAL_CONSUMED: 'Approval đã được sử dụng. Xem kết quả job hoặc xin duyệt lại.',
    APPROVAL_REVOKED: 'Approval đã bị hủy.',
    DEPLOYMENT_ALREADY_STARTED: 'Job đã bắt đầu, approval đã được tiêu thụ.',
    APPROVAL_STILL_VALID: 'Approval hiện tại vẫn còn hiệu lực.',
    RUNNER_ATTEMPT_REQUIRES_REVIEW: 'Lần commit trước bị gián đoạn. Cần đối soát job trước khi thử tiếp.',
  };
  if (error.code === 'PIN_INVALID') return `PIN sai. Thẻ còn ${error.retries} lượt thử.`;
  if (error.code === 'CARD_SIGNED_BACKEND_REJECTED') {
    return `Thẻ đã ký và lưu biên nhận, backend chưa chấp nhận. Mã ${error.backend_error?.code || 'BACKEND_REJECTED'}.`;
  }
  return messages[error.code] || error.code || error.message || 'Thao tác chưa thành công.';
}

async function request(role, path, body, local = false, method = 'POST') {
  const base = local ? bridgeBase : '';
  const headers = { Authorization: `Bearer ${state.config.tokens[role]}` };
  if (local) headers['X-Bridge-Token'] = state.config.pairing;
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  if (method !== 'GET') headers['Idempotency-Key'] = crypto.randomUUID();
  let response;
  try {
    response = await fetch(base + path, { method, headers, cache: 'no-store',
      ...(body !== undefined ? { body: JSON.stringify(body) } : {}),
      signal: AbortSignal.timeout(path.endsWith('/run') ? 240000 : 20000) });
  } catch {
    throw new Error('Mất kết nối dịch vụ. Job cài cần được đọc lại bằng cùng deployment ID trước khi xử lý tiếp.');
  }
  const result = await response.json().catch(() => ({}));
  if (!response.ok) throw Object.assign(new Error(), result.detail || { code: `HTTP_${response.status}` });
  return result;
}

const api = (role, path, body, method) => request(role, path, body, false, method);
const card = (path, body, method) => request('approver', path, body, true, method);

function render() {
  const ready = Boolean(state.config);
  const keyUnavailable = ['EXPIRED', 'REVOKED'].includes(state.registry?.key_status);
  const pinDue = Boolean(state.registry?.pin_change_required);
  for (const button of document.querySelectorAll('button')) button.disabled = !ready || state.busy;
  el('artifact').disabled = !ready || state.busy;
  el('disconnect').disabled = !ready || state.busy || !state.connected;
  el('challenge').disabled = !state.request || state.request.status !== 'PENDING_APPROVAL' || state.busy || keyUnavailable || pinDue;
  el('sign').disabled = !state.challenge || !state.connected || state.busy || keyUnavailable || pinDue;
  const issued = state.approval?.effective && state.approval.status === 'ISSUED';
  el('revoke').disabled = !issued || state.busy || keyUnavailable || pinDue;
  el('emergency').disabled = !issued || state.busy;
  el('prepare').disabled = !issued || state.busy || keyUnavailable || pinDue;
  el('run').disabled = !state.job || !['PREPARED', 'STARTED', 'UNKNOWN'].includes(state.job.status) || state.busy;
  el('read-card').disabled = !state.connected || state.busy || state.registry?.key_status==='REVOKED';
  el('save-profile').disabled = !state.connected || state.busy || keyUnavailable || pinDue;
  el('sync-profile').disabled = !state.connected || state.busy || keyUnavailable || pinDue;
  el('recover').disabled = !state.connected || state.busy || keyUnavailable || pinDue;
  el('archive-receipts').disabled = !state.connected || state.busy || keyUnavailable || pinDue;
  el('change-pin').disabled = !state.connected || state.busy || state.registry?.key_status==='REVOKED';
  el('fill-pin').hidden = !state.pin;
  const registry = state.registry;
  el('key-lifetime').textContent = registry ?
    `Khóa v${registry.key_version} · hết hạn ${new Date(registry.key_expires_at * 1000).toLocaleString('vi-VN')} · ` +
    (registry.key_status==='REVOKED' ? 'Thẻ đã thu hồi, cần Admin cấp lại.' : keyUnavailable ? 'Đã đến hạn thay khóa. Điền PIN và bấm Xác thực PIN và đọc hồ sơ để tự thay.' : registry.key_warning ?
      `Còn ${registry.key_days_remaining} ngày. Hệ thống sẽ tự thay ở lần xác thực PIN sau khi đến hạn.` : `Còn ${registry.key_days_remaining} ngày sử dụng.`)
    : 'Chưa đọc được hạn khóa thẻ. Bấm Đọc lại lịch sử để kiểm tra.';
  el('key-lifetime').classList.toggle('error', Boolean(registry?.key_warning || keyUnavailable));
  el('pin-lifetime').textContent = registry?.pin_expires_at ?
    `Chu kỳ đổi PIN ${registry.pin_validity_days} ngày. Hạn đổi ${new Date(registry.pin_expires_at * 1000).toLocaleString('vi-VN')}. ` +
    (pinDue ? 'Đã đến hạn. Điền PIN cũ và PIN mới trong phần Đổi PIN để tiếp tục.' :
      `Còn ${registry.pin_days_remaining} ngày${registry.pin_warning ? ', cần chuẩn bị đổi PIN.' : '.'}`) : 'Chưa đọc được hạn đổi PIN.';
  el('pin-lifetime').classList.toggle('error', Boolean(registry?.pin_warning));
  if (pinDue) el('change-pin-panel').open = true;
  el('selected-request').textContent = state.request
    ? `Đang chọn ${state.request.id} · ${actions[state.request.action]} · revision ${state.request.revision} · ${state.request.status}`
    : 'Chưa chọn yêu cầu.';
  el('approval-state').textContent = state.approval
    ? `Approval ${state.approval.id} · ${state.approval.status} · counter ${state.approval.sign_counter}`
    : 'Chưa có approval được chọn.';
  el('job-state').textContent = state.job
    ? `Job ${state.job.id} · ${state.job.status}${state.job.observed_hash ? ` · SHA-256 ${state.job.observed_hash}` : ''}`
    : 'Chưa có job. Approval được tiêu thụ khi commit.';
}

async function perform(action) {
  if (state.busy || !state.config) return;
  state.busy = true;
  render();
  try {
    await action();
  } catch (error) {
    if (['BRIDGE_SESSION_MISMATCH', 'CARD_SESSION_EXPIRED', 'CARD_RESET'].includes(error.code)) state.connected = false;
    message(errorText(error), true);
    event(errorText(error));
  } finally {
    state.busy = false;
    render();
  }
}

function reason() {
  const value = el('reason').value.trim();
  if (value.length < 3) throw new Error('Điền lý do ít nhất 3 ký tự.');
  return value;
}

function pin() {
  const value = el('pin').value;
  el('pin').value = '';
  if (!/^[0-9]{6,12}$/.test(value)) throw new Error('Điền PIN gồm 6–12 chữ số.');
  return value;
}

function cell(row, text) {
  const value = document.createElement('td');
  value.textContent = text;
  row.append(value);
  return value;
}

function button(parent, text, action) {
  const control = document.createElement('button');
  control.textContent = text;
  control.addEventListener('click', () => perform(action));
  parent.append(control);
}

function selectRequest(row) {
  state.request = row;
  state.challenge = null;
  state.approval = state.history.approvals.filter((entry) => entry.request_id === row.id)
    .sort((left, right) => right.revision - left.revision || right.received_at - left.received_at)[0] || null;
  state.job = state.history.deployments.filter((entry) => entry.request_id === row.id)
    .sort((left, right) => right.prepared_at - left.prepared_at)[0] || null;
  el('descriptor').textContent = 'Lấy bản mô tả để kiểm tra nội dung trước khi ký.';
}

async function refresh() {
  const project = state.config.project_id;
  state.registry = await api('approver', `/cards/${state.config.card_id}`, undefined, 'GET');
  if (state.challenge && (state.registry.key_status === 'EXPIRED' || state.registry.pin_change_required ||
      state.challenge.descriptor.key_version !== state.registry.key_version)) {
    state.challenge = null;
    el('descriptor').textContent = 'Khóa đã hết hạn hoặc đã thay. Xác thực PIN nếu cần rồi lấy bản mô tả mới để ký.';
  }
  state.history = await api('auditor', `/projects/${project}/history`, undefined, 'GET');
  const device = await api('auditor', `/devices/${state.config.device.id}/deployments`, undefined, 'GET');
  state.current = device.current_deployment_id;
  el('current-state').textContent = state.current ? `Deployment hiện hành ${state.current}` : 'Chưa có deployment hiện hành trong registry.';
  const body = el('requests');
  body.replaceChildren();
  for (const row of [...state.history.requests].reverse()) {
    const line = document.createElement('tr');
    cell(line, row.id.slice(0, 8));
    cell(line, actions[row.action]);
    cell(line, String(row.revision));
    cell(line, row.status);
    const approvals = state.history.approvals.filter((entry) => entry.request_id === row.id);
    cell(line, approvals.map((entry) => entry.status).join(', ') || '—');
    button(cell(line, ''), 'Chọn', async () => { selectRequest(row); message('Đã chọn yêu cầu.'); });
    body.append(line);
  }
  const jobs = el('deployments');
  jobs.replaceChildren();
  for (const job of [...device.deployments].reverse()) {
    const line = document.createElement('tr');
    const approval = state.history.approvals.find((entry) => entry.id === job.approval_id);
    cell(line, job.id.slice(0, 8) + (job.id === state.current ? ' · hiện hành' : ''));
    cell(line, approval?.descriptor.version_name || '—');
    cell(line, job.status);
    cell(line, job.observed_hash || '—');
    const controls = cell(line, '');
    if (job.status === 'SUCCEEDED' && job.id !== state.current) {
      button(controls, 'Tạo rollback về bản này', async () => {
        const created = await api('developer', '/rollback-requests', {
          target_deployment_id: job.id, approver_id: state.config.users.approver, reason: reason(),
        });
        await submit(created);
        event('Developer đã tạo yêu cầu ROLLBACK riêng.');
      });
    }
    if (['PREPARED', 'STARTED', 'UNKNOWN'].includes(job.status)) {
      button(controls, 'Chọn job', async () => {
        selectRequest(state.history.requests.find((entry) => entry.id === job.request_id));
        state.job = job;
      });
    }
    jobs.append(line);
  }
  if (state.request) {
    const selected = state.history.requests.find((row) => row.id === state.request.id);
    if (selected) {
      state.request = selected;
      state.approval = state.history.approvals.filter((entry) => entry.request_id === selected.id)
        .sort((left, right) => right.revision - left.revision || right.received_at - left.received_at)[0] || null;
    }
  }
  if (state.job) state.job = state.history.deployments.find((row) => row.id === state.job.id) || state.job;
}

async function submit(row) {
  const result = await api('developer', `/release-requests/${row.id}/submit`, { revision: row.revision });
  await refresh();
  selectRequest(result);
  message('Đã gửi yêu cầu. Approver có thể lấy bản mô tả và ký.');
}

async function connect() {
  const info = await card('/connect', { reader: state.config.reader });
  if (info.card_id !== state.config.card_id) {
    await card('/disconnect');
    throw new Error('Thẻ đang chạy khác thẻ demo đã cấu hình. Mở lại launcher để cập nhật.');
  }
  state.connected = true;
  const storage = await card('/storage', undefined, 'GET');
  el('card-state').textContent = `Đã SELECT ReleasePass · card ${info.card_id} · PIN còn ${info.retries}/3 · ${storage.receipt_count}/${storage.receipt_capacity} biên nhận`;
  event('Đã kết nối Oracle qua Windows PC/SC.');
  message('Thẻ đã kết nối.');
}

function showChallenge(challenge) {
  state.challenge = challenge;
  el('descriptor').textContent = JSON.stringify({ ...challenge.descriptor,
    action_name: actions[challenge.descriptor.action], descriptor_hash: challenge.descriptor_hash,
    challenge_expires_at: challenge.expires_at }, null, 2);
  message('Kiểm tra bản mô tả, nhập PIN mới rồi bấm Ký quyết định đang hiển thị.');
}

el('artifact').addEventListener('change', () => {
  const artifact = state.config.artifacts.find((row) => row.id === el('artifact').value);
  el('artifact-info').textContent = artifact ? `${artifact.package_name} · v${artifact.version_name} · ${artifact.size} byte · SHA-256 ${artifact.sha256}` : '';
});
el('create').addEventListener('click', () => perform(async () => {
  const created = await api('developer', '/release-requests', {
    project_id: state.config.project_id, artifact_id: el('artifact').value,
    environment_id: state.config.device.environment_id, device_id: state.config.device.id,
    approver_id: state.config.users.approver, reason: reason(),
  });
  await submit(created);
  event('Developer đã tạo và gửi yêu cầu phát hành.');
}));
el('refresh').addEventListener('click', () => perform(async () => { await refresh(); message('Đã đọc lại lịch sử từ backend.'); }));
el('save-pin-policy').addEventListener('click', () => perform(async () => {
  const days = Number(el('pin-days').value);
  if (!Number.isInteger(days) || days < 1 || days > 365) throw new Error('Chọn chu kỳ đổi PIN từ 1 đến 365 ngày.');
  await api('admin', `/cards/${state.config.card_id}/pin-policy`, { pin_validity_days: days });
  await refresh();
  event(`Admin đã đặt chu kỳ đổi PIN ${days} ngày.`);
  message('Đã lưu chu kỳ đổi PIN. Khi đến hạn, người dùng chọn PIN mới trên thẻ.');
}));
el('save-rotation-policy').addEventListener('click', () => perform(async () => {
  const days = Number(el('rotation-days').value);
  if (!Number.isInteger(days) || days < 1 || days > 365) throw new Error('Chọn chu kỳ từ 1 đến 365 ngày.');
  await api('admin', `/cards/${state.config.card_id}/rotation-policy`, { key_validity_days: days });
  await refresh();
  event(`Admin đã đặt chu kỳ tự thay khóa ${days} ngày.`);
  message('Đã lưu chu kỳ. Khi đến hạn, hệ thống tự thay khóa lúc chủ thẻ xác thực PIN.');
}));
el('connect').addEventListener('click', () => perform(connect));
el('disconnect').addEventListener('click', () => perform(async () => {
  await card('/disconnect');
  state.connected = false;
  el('card-state').textContent = 'Đã ngắt thẻ.';
}));
el('challenge').addEventListener('click', () => perform(async () => {
  showChallenge(await api('approver', `/release-requests/${state.request.id}/signing-challenges`, {
    revision: state.request.revision, card_id: state.config.card_id,
  }));
  event('Backend đã ký challenge cho yêu cầu đang chờ.');
}));
el('revoke').addEventListener('click', () => perform(async () => {
  showChallenge(await api('approver', `/approvals/${state.approval.id}/revocation-challenges`, {
    card_id: state.config.card_id, reason: reason(),
  }));
  event('Đã tạo challenge hủy duyệt riêng.');
}));
el('fill-pin').addEventListener('click', () => { el('pin').value = state.pin; });
el('sign').addEventListener('click', () => perform(async () => {
  const result = await card('/decisions/sign', { challenge_id: state.challenge.id, pin: pin() });
  const kind = result.approval.kind === 'REVOCATION' ? 'Hủy duyệt' : 'Duyệt';
  state.challenge = null;
  await refresh();
  event(`${kind} đã được thẻ ký và backend chấp nhận.`);
  message(`${kind} thành công. Chữ ký ECDSA và descriptor đã được backend kiểm tra.`);
}));
el('prepare').addEventListener('click', () => perform(async () => {
  state.job = await api('operator', '/deployments/prepare', { approval_id: state.approval.id, runner_id: state.config.runner_id });
  event('Operator đã chuẩn bị job và khóa thiết bị.');
  message('Job PREPARED. Bấm Chạy cài / đối soát job để gọi runner.');
}));
el('run').addEventListener('click', () => perform(async () => {
  const id = state.job.id;
  message(`Runner đang kiểm tra và xử lý job ${id}. Giữ trang mở để nhận kết quả.`);
  const result = await request('operator', `/deployments/${id}/run`, undefined, true);
  state.job = result;
  await refresh();
  event(`Runner đã trả kết quả ${result.status}.`);
  message(`Job ${result.status}${result.observed_hash ? ` · Hash APK đã cài ${result.observed_hash}` : ''}`);
}));
el('emergency').addEventListener('click', () => perform(async () => {
  await api('admin', `/approvals/${state.approval.id}/emergency-revoke`, { reason: reason() });
  await refresh();
  event('Admin đã hủy khẩn cấp approval, backend ghi audit.');
  message('Approval đã được hủy khẩn cấp.');
}));
el('read-card').addEventListener('click', () => perform(async () => {
  const verified = await card('/verify-pin', { pin: pin() });
  if (verified.key_rotated) {
    state.challenge = null;
    event(`Hệ thống đã tự thay khóa trên thẻ sang v${verified.key_version}.`);
    await refresh();
  }
  state.registry = await api('approver', `/cards/${state.config.card_id}`, undefined, 'GET');
  if (verified.pin_change_required) {
    message('PIN đã đúng và đến hạn đổi. Điền lại PIN cũ ở ô PIN, chọn PIN mới trong phần Đổi PIN bên dưới.', true);
    return;
  }
  const profile = (await card('/profile', undefined, 'GET')).profile;
  el('display-name').value = profile.display_name;
  el('email').value = profile.email;
  el('department').value = profile.department;
  el('employee-code').textContent = `Mã nhân viên bất biến ${profile.employee_code}`;
  const result = await card('/receipts?offset=0&limit=32', undefined, 'GET');
  el('receipts').textContent = JSON.stringify(result.receipts.map((receipt) => ({ index: receipt.index,
    action: actions[receipt.descriptor.action], counter: receipt.sign_counter,
    package: receipt.descriptor.package_name, version: receipt.descriptor.version_name,
    apk_sha256: receipt.descriptor.apk_sha256, challenge_id: receipt.descriptor.challenge_id })), null, 2);
  message(`Đã đọc hồ sơ và ${result.total} biên nhận từ thẻ.`);
}));
el('save-profile').addEventListener('click', () => perform(async () => {
  await card('/profile', { display_name: el('display-name').value, email: el('email').value, department: el('department').value });
  event('Đã cập nhật hồ sơ mã hóa trên thẻ.');
  message('Đã lưu hồ sơ vào thẻ.');
}));
el('sync-profile').addEventListener('click', () => perform(async () => {
  await card('/profile/sync');
  message('Đã đồng bộ hồ sơ về backend.');
}));
el('recover').addEventListener('click', () => perform(async () => {
  const index = Number(el('receipt-index').value);
  if (!Number.isInteger(index) || index < 0 || index > 31) throw new Error('Chỉ số biên nhận cần từ 0 đến 31.');
  await card('/decisions/complete', { receipt_index: index });
  state.challenge = null;
  await refresh();
  event('Đã gửi lại biên nhận có sẵn, không tạo chữ ký mới.');
  message('Backend đã nhận biên nhận. Xem trạng thái approval trong lịch sử.');
}));
el('archive-receipts').addEventListener('click', () => perform(async () => {
  const result = await card('/receipts/archive');
  el('receipts').textContent = JSON.stringify(result, null, 2);
  message(`Đã lưu ${result.archived} biên nhận ở backend và giải phóng chỗ trên thẻ. Bộ đếm ký được giữ nguyên.`);
}));
el('read-archived').addEventListener('click', () => perform(async () => {
  const offset = Number(el('archive-offset').value);
  if (!Number.isInteger(offset) || offset < 0) throw new Error('Vị trí lịch sử cần là số nguyên không âm.');
  const result = await api('approver', `/me/receipt-archives?offset=${offset}&limit=100`, undefined, 'GET');
  el('receipts').textContent = JSON.stringify(result, null, 2);
  message(`Backend lưu ${result.total} biên nhận đã xác minh; đang hiển thị từ vị trí ${offset}, tối đa 100 bản.`);
}));
el('change-pin').addEventListener('click', () => perform(async () => {
  const oldPin = pin();
  const newPin = el('new-pin').value;
  const confirm = el('confirm-pin').value;
  el('new-pin').value = '';
  el('confirm-pin').value = '';
  if (!/^[0-9]{6,12}$/.test(newPin) || newPin !== confirm) throw new Error('PIN mới cần đủ 6–12 chữ số và hai ô phải khớp.');
  if (newPin === oldPin) throw new Error('PIN mới cần khác PIN hiện tại.');
  try {
    await card('/change-pin', { old_pin: oldPin, new_pin: newPin });
  } catch (error) {
    if (error.pin_changed) {
      state.pin = newPin;
      state.connected = false;
    }
    throw error;
  }
  state.pin = newPin;
  state.connected = false;
  await refresh();
  el('card-state').textContent = 'Đã đổi PIN và đóng phiên. Kết nối lại thẻ để dùng PIN mới.';
  event('Đã đổi PIN và mã hóa lại toàn bộ hồ sơ, biên nhận.');
  message('Đổi PIN thành công. PIN mới được giữ trong bộ nhớ tab này để bạn thử tiếp.');
}));
el('logout').addEventListener('click', () => perform(async () => {
  if (state.connected) await card('/disconnect');
  for (const role of Object.keys(state.config.tokens)) await api(role, '/auth/logout');
  sessionStorage.removeItem('releasepass.lab');
  state.config = null;
  state.pin = '';
  state.connected = false;
  message('Đã đăng xuất. Mở lại bằng scripts/open_lab.py.');
}));

async function initialize() {
  try {
    const launch = new URLSearchParams(location.hash.slice(1)).get('launch');
    if (launch) {
      const bytes = Uint8Array.from(atob(launch.replace(/-/g, '+').replace(/_/g, '/')), (char) => char.charCodeAt(0));
      state.config = JSON.parse(new TextDecoder().decode(bytes));
      state.pin = state.config.pin || '';
      delete state.config.pin;
      history.replaceState(null, '', location.pathname);
      sessionStorage.setItem('releasepass.lab', JSON.stringify(state.config));
    } else {
      state.config = JSON.parse(sessionStorage.getItem('releasepass.lab') || 'null');
    }
    if (!state.config) throw new Error('Chạy .\.venv\Scripts\python.exe scripts/open_lab.py để mở phiên demo.');
    el('target').textContent = `${state.config.device.name} · ${state.config.device.serial} · runner ${state.config.runner_id}`;
    const options = el('artifact');
    options.replaceChildren();
    for (const artifact of state.config.artifacts) {
      const option = document.createElement('option');
      option.value = artifact.id;
      option.textContent = `${artifact.package_name} · v${artifact.version_name} · ${artifact.sha256.slice(0, 12)}`;
      options.append(option);
    }
    options.dispatchEvent(new Event('change'));
    await refresh();
    el('rotation-days').value = String(state.registry.key_validity_days);
    el('pin-days').value = String(state.registry.pin_validity_days);
    message('Phiên lab đã sẵn sàng. Các nút gọi API bằng đúng tài khoản demo của từng vai trò.');
  } catch (error) {
    message(errorText(error), true);
  }
  render();
}

setInterval(() => {
  if (!state.busy && state.config && !document.hidden) perform(refresh);
}, 15000);
initialize();
