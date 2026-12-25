'use strict';
(() => {
  const $ = id => document.getElementById(id);
  const handoff = new URLSearchParams(location.hash.slice(1));
  const pinView = handoff.get('view') === 'pin';
  document.body.classList.toggle('pin-view', pinView);
  let token = null, user = null, busy = false, info = null, verified = false, readerName = null;
  let profileLoaded = false, loadedRequest = null, challenge = null;
  let borrowedSession = false, embeddingOrigin = null;
  let loadedJob = null;
  let revocation = null;
  let slots = null, createOperation = null, createName = null;
  let ownerDirectory = [];
  const observedSlots = new Map();
  const ownerName = id => id === user?.id ? user.username
    : ownerDirectory.find(account => account.id === id)?.username || `Chủ thẻ ${id}`;
  let adminDraft = null;
  let activeFeedback = null;
  let pinNeedsReconnect = false;
  const trace = [];
  const messages = {
    AUTH_INVALID: 'Phiên đăng nhập đã hết hạn. Đăng nhập lại để tiếp tục.',
    APPROVER_REQUIRED: 'Tài khoản cần role Approver để thao tác thẻ; Admin chỉ có thể cấp thẻ mới.',
    FORBIDDEN: 'Bạn không có quyền thực hiện thao tác này.',
    ADMIN_PROFILE_REQUIRED: 'Hồ sơ định danh và ảnh do Admin quản lý. Chủ thẻ chỉ tự cập nhật email.',
    EMPLOYEE_CODE_IMMUTABLE: 'Mã nhân viên cố định trên thẻ; muốn đổi mã cần cấp lại thẻ.',
    PROFILE_SYNC_REQUIRED: 'Thẻ có thể đã ghi một phần thay đổi nhưng chưa xác nhận đồng bộ xong. Admin đọc lại hồ sơ bằng PIN chủ thẻ trước khi hoàn tất cập nhật.',
    PIN_INVALID: 'PIN không đúng.', CARD_BLOCKED: 'Thẻ đã khóa vì nhập sai PIN quá số lần cho phép.',
    PIN_REUSED: 'PIN mới trùng PIN hiện tại hoặc PIN của lần đổi liền trước.',
    PIN_FORMAT_INVALID: 'PIN phải gồm đúng 6 chữ số.', CARD_AUTH_REQUIRED: 'Hãy xác thực PIN trước.',
    PIN_REQUIRED: 'Hãy xác thực PIN trước.', BRIDGE_SESSION_MISMATCH: 'Hãy kết nối lại thẻ.',
    CARD_OWNER_MISMATCH: 'Thẻ đang kết nối không thuộc tài khoản này.',
    READER_BUSY: 'Đầu đọc đang được chương trình hoặc phiên khác sử dụng.',
    NO_READER: 'Không tìm thấy đầu đọc. Kiểm tra Oracle Simulator đã chạy.',
    ADMIN_REQUIRED: 'Chỉ Admin được tạo hoặc đổi thẻ giả lập.',
    VIRTUAL_CARD_NOT_READY: 'Thẻ chưa tạo xong. Tải lại danh sách hoặc thử lại đúng thao tác tạo cũ.',
    VIRTUAL_CARD_LIMIT: 'Đã có 50 thẻ giả lập. Không thể tạo thêm.',
    VIRTUAL_CARDS_UNAVAILABLE: 'Chức năng tạo thẻ chỉ có trên bridge Oracle PC/SC.',
    CARD_IMAGE_NOT_INDEXED: 'Chưa tìm thấy thẻ đang hoạt động của tài khoản này. Admin cần kiểm tra thẻ đã cấp.',
    CARD_APPLET_BUILD_MISSING: 'Chưa có bản applet PIN 6 số để tạo thẻ mới.',
    CARD_RUNTIME_FAILED: 'Oracle chưa thực hiện được thao tác. Tải lại danh sách thẻ để kiểm tra; dữ liệu thẻ cũ được giữ nguyên.',
    CARD_SESSION_EXPIRED: 'Phiên thẻ đã hết hạn. Kết nối và xác thực lại.',
    CARD_REVOKED: 'Thẻ đã bị thu hồi.', CARD_REVOKED_ON_CARD: 'Thẻ đã ghi nhận trạng thái thu hồi.',
    BACKEND_UNAVAILABLE: 'Chưa kết nối được backend. Kiểm tra hệ thống đã bật.',
    PIN_CHANGED_SYNC_REQUIRED: 'PIN đã đổi trên thẻ nhưng chưa đồng bộ xong. Kết nối lại bằng PIN MỚI.',
    COMPARISON_STALE: 'Bản so sánh đã cũ. Tải lại yêu cầu trước khi ký.',
    APPROVER_MISMATCH: 'Bạn không phải người được chỉ định duyệt yêu cầu này.',
    SELF_APPROVAL_FORBIDDEN: 'Không được ký yêu cầu do chính mình tạo.',
    DEVICE_BUSY: 'Thiết bị đang có lượt triển khai chưa hoàn tất.',
    EMULATOR_UNAVAILABLE: 'Hãy bật Android Emulator và đợi Android khởi động xong, rồi tải lại lượt triển khai để chạy.',
    OPERATOR_MISMATCH: 'Chỉ Approver đã chuẩn bị lượt triển khai này và còn role trong dự án mới được chạy.',
    OPERATOR_REQUIRED: 'Tài khoản cần role Approver để chạy triển khai.',
    APPROVER_REQUIRED: 'Tài khoản cần role Approver trong dự án để thao tác thẻ hoặc triển khai.',
    RUNNER_ATTEMPT_REQUIRES_RECONCILIATION: 'Lượt này đã chạy hoặc đang cần đối soát. Không cài lặp lại.',
  };
  const isApprover = () => !!user?.memberships.some(m => m.role === 'APPROVER');
  const isCardholder = () => !!user?.memberships.some(m => ['APPROVER','DEVELOPER'].includes(m.role));
  const isDeployer = () => !!user?.memberships.some(m => m.role === 'APPROVER');
  const ownsCard = () => !!info?.personalized && info.user_id === user?.id;
  const text = (id, value) => { $(id).textContent = value ?? '—'; };
  function feedback(id, value, tone = '') {
    const element = $(id);
    element.textContent = value; element.className = `form-feedback ${tone}`;
    element.hidden = false; element.setAttribute('role', tone === 'error' ? 'alert' : 'status');
  }
  function message(value, tone = '') {
    text('message', value); $('message').className = tone;
    if (activeFeedback) feedback(activeFeedback, value, tone);
  }
  function clearPasswords() {
    document.querySelectorAll('input[type=password]').forEach(input => { input.value = ''; });
  }
  function clearAdminDraft() {
    adminDraft = null; $('admin-profile-form').reset(); $('enroll-form').reset();
    $('enroll-feedback').hidden = true; $('enroll-feedback').textContent = '';
    for (const id of ['admin-photo-preview', 'enroll-photo-preview']) {
      $(id).hidden = true; $(id).removeAttribute('src');
    }
  }
  function clearCard() {
    info = null; verified = false; profileLoaded = false; challenge = null; revocation = null;
    for (const id of ['employee-code', 'display-name', 'department', 'job-title', 'email']) $(id).value = '';
    text('profile-source', 'Chưa đọc hồ sơ từ thẻ.');
    $('photo').hidden = true; $('photo').removeAttribute('src');
    $('sign-ack').checked = false;
  }
  function paint() {
    $('login-panel').hidden = !!user;
    $('workspace').hidden = !user;
    $('logout').hidden = !user || borrowedSession;
    $('owner-tools').hidden = !isCardholder() || pinView;
    $('profile-panel').hidden = !isCardholder() || pinView;
    $('approver-panels').hidden = !isCardholder();
    $('pin-panel').hidden = !isCardholder() || !pinView;
    document.querySelectorAll('[data-card-only]').forEach(section => {
      section.hidden = pinView || (section.hasAttribute('data-approval-only') && !isApprover());
    });
    $('enroll-panel').hidden = !user?.is_admin || pinView;
    $('admin-profile-panel').hidden = !user?.is_admin || pinView;
    $('reader-panel').hidden = pinView ? !isCardholder() : !user?.is_admin && !isCardholder();
    $('runner-panel').hidden = !isDeployer() || pinView;
    $('trace').closest('section').hidden = !user?.is_admin && !isCardholder();
    document.querySelectorAll('button,input,select').forEach(el => { el.disabled = busy; });
    const enabled = (id, condition) => { $(id).disabled = busy || !condition; };
    enabled('connect', !!user && !!readerName);
    enabled('disconnect', !!info);
    enabled('read-status', !!info);
    const usable = ownsCard() && info?.retries > 0 && isCardholder();
    enabled('verify', usable);
    enabled('change-pin', usable);
    $('change-form').querySelectorAll('input').forEach(field => { field.disabled = busy || !usable; });
    text('pin-ready', !info ? (pinNeedsReconnect
      ? 'Phiên đã kết thúc sau khi đổi PIN. Bấm kết nối lại và dùng PIN MỚI vừa đặt.'
      : 'Chưa kết nối thẻ. Kết nối tại khu vực kết nối chung trước khi đổi PIN.')
      : !info.personalized ? 'Thẻ chưa được cấp PIN. Admin cần cấp thẻ trước.'
        : !ownsCard() ? 'Thẻ đang chọn không thuộc tài khoản này. Nhờ Admin chọn đúng thẻ của bạn.'
          : info.retries === 0 ? 'Thẻ đã khóa vì nhập sai PIN 3 lần. Admin cần thu hồi và cấp thẻ mới.'
            : 'Đã kết nối đúng thẻ. Nhập PIN hiện tại và PIN mới để đổi.');
    for (const id of ['read-profile', 'prepare-sign', 'read-photo', 'archive'])
      enabled(id, usable && verified && (!['prepare-sign'].includes(id) || isApprover()) && (id !== 'prepare-sign' || !!loadedRequest));
    enabled('save-profile', usable && verified && profileLoaded);
    enabled('sync-profile', usable && verified && profileLoaded);
    enabled('sign', usable && verified && !!challenge);
    enabled('sign-ack', usable && verified && !!challenge);
    enabled('sign-pin', usable && verified && !!challenge);
    enabled('prepare-revoke', usable && verified);
    enabled('revoke', usable && verified && !!revocation);
    enabled('load-request', !!user && isApprover());
    enabled('enroll', !!user?.is_admin && !!info && !info.personalized && !!$('enroll-owner').value);
    enabled('create-card', !!user?.is_admin && !!slots);
    enabled('select-card', !!user?.is_admin && !!slots && $('virtual-card-select').value !== slots.active);
    text('enroll-status', !info ? 'Kết nối một thẻ chưa cá nhân hóa để cấp thẻ mới.'
      : info.personalized ? `Thẻ ${info.card_id} đã được cấp cho một chủ thẻ. Không thể cấp đè cho tài khoản khác; cần thẻ giả lập mới chưa cá nhân hóa.`
        : !$('enroll-owner').value ? 'Chưa có người duyệt đủ điều kiện nhận thẻ. Tạo tài khoản và gán role Approver; mỗi người chỉ có một thẻ đang hoạt động.'
          : 'Thẻ chưa cá nhân hóa. Chọn chủ thẻ và tạo PIN đúng 6 chữ số.');
    $('enroll-form').querySelectorAll('input,select').forEach(field => {
      field.disabled = busy || !user?.is_admin || !info || info.personalized;
    });
    enabled('sync-control', !!user?.is_admin && !!info?.personalized);
    enabled('admin-read', !!user?.is_admin && !!readerName);
    enabled('admin-save', !!user?.is_admin && !!adminDraft);
    $('admin-profile-form').querySelectorAll('input').forEach(el => { el.disabled = busy || !adminDraft; });
    enabled('run-job', isDeployer() && loadedJob?.status === 'PREPARED');
    $('profile-form').querySelectorAll('input').forEach(el => {
      el.disabled = busy || !verified || !profileLoaded;
    });
    text('card-status', info ? (info.personalized ? 'Đã kết nối · Thẻ đã được cấp' : 'Đã kết nối · Thẻ chưa có PIN') : 'Chưa kết nối');
    text('card-owner', !info ? 'Kết nối thẻ để đọc danh tính.'
      : info.personalized ? ownerName(info.user_id) : 'Chưa cấp cho người dùng nào.');
    text('card-id', info?.card_id);
    text('key-version', info?.key_version);
    text('tries', info?.retries);
    text('verified', verified ? 'Đã xác thực PIN và kiểm tra bằng chứng ECC từ thẻ.' : 'Chưa xác thực thẻ.');
  }
  function addTrace(events) {
    trace.push(...(events || []));
    if (trace.length > 200) trace.splice(0, trace.length - 200);
    $('trace').replaceChildren();
    for (const event of [...trace].reverse()) {
      const row = document.createElement('tr');
      for (const value of [event.operation || event.ins, event.tx, event.rx,
        `${event.sw || '—'} · ${event.status} · ${event.duration_ms} ms`]) {
        const cell = document.createElement('td'); cell.textContent = value; row.append(cell);
      }
      $('trace').append(row);
    }
  }
  async function api(path, method = 'GET', body) {
    let response;
    try {
      response = await fetch('/card-console/' + path, { method, credentials: 'omit', cache: 'no-store',
        headers: { ...(token ? { Authorization: 'Bearer ' + token } : {}),
          ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}) },
        ...(body !== undefined ? { body: JSON.stringify(body) } : {}) });
    } catch { throw new Error('Mất kết nối tới bridge. Kết quả thao tác chưa xác định; hãy đọc lại trạng thái, không tự thử lại PIN.'); }
    const data = await response.json();
    addTrace(data.events);
    const result = Object.hasOwn(data, 'result') ? data.result : data;
    if (!response.ok) {
      const detail = result.detail || result.error || result;
      const error = new Error(messages[detail.code] || detail.message || `Thao tác bị từ chối (${detail.code || response.status}).`);
      error.code = detail.code; error.status = response.status; error.retries = detail.retries;
      throw error;
    }
    return result;
  }
  const card = async (path, method = 'GET', body) => {
    const result = await api('bridge/' + path, method, body);
    if (user?.is_admin && slots && ['connect', 'session', 'enrollments/personalize'].includes(path)) {
      if (typeof result.personalized === 'boolean') observedSlots.set(slots.active, result);
      else if (path === 'enrollments/personalize') observedSlots.delete(slots.active);
      showSlots(slots, $('virtual-card-select').value);
    }
    return result;
  };
  async function run(action, feedbackId = null) {
    if (busy) return;
    activeFeedback = feedbackId;
    busy = true; paint();
    if (feedbackId === 'enroll-feedback') {
      $('enroll').textContent = 'Đang cấp thẻ…'; $('enroll-form').setAttribute('aria-busy', 'true');
    }
    if (feedbackId === 'pin-feedback') {
      $('change-pin').textContent = 'Đang đổi PIN…'; $('change-form').setAttribute('aria-busy', 'true');
    }
    if (feedbackId === 'signing-feedback') $('prepare-sign').textContent = 'Đang lấy bản mô tả…';
    message('Đang thực hiện, vui lòng đợi…');
    try { await action(); }
    catch (error) {
      if (error.code === 'PIN_INVALID') {
        verified = false; if (info && Number.isInteger(error.retries)) info.retries = error.retries;
      }
      if (error.code === 'CARD_BLOCKED') { verified = false; if (info) info.retries = 0; }
      if (['AUTH_INVALID', 'AUTH_REQUIRED', 'ACCOUNT_DISABLED', 'APPROVER_REQUIRED'].includes(error.code)) {
        token = null; user = null; clearCard(); clearPasswords(); trace.length = 0; addTrace([]);
      } else if (['CARD_SESSION_EXPIRED', 'BRIDGE_SESSION_MISMATCH', 'PIN_CHANGED_SYNC_REQUIRED'].includes(error.code)) clearCard();
      else if (error.code === 'CARD_AUTH_REQUIRED' || error.code === 'PIN_REQUIRED') verified = false;
      if (feedbackId === 'signing-feedback') text('descriptor', 'Chưa lấy được bản mô tả ký. Xem thông báo ngay phía trên.');
      message(error.message + (Number.isInteger(error.retries) ? ` Còn ${error.retries} lần thử.` : ''), 'error');
    } finally {
      busy = false; paint();
      if (feedbackId === 'enroll-feedback') {
        $('enroll').textContent = 'Cấp thẻ và tạo PIN'; $('enroll-form').removeAttribute('aria-busy');
        $(feedbackId).scrollIntoView({ block: 'nearest', behavior: 'smooth' });
      }
      if (feedbackId === 'pin-feedback') {
        $('change-pin').textContent = 'Đổi PIN trên thẻ'; $('change-form').removeAttribute('aria-busy');
        $(feedbackId).scrollIntoView({ block: 'nearest', behavior: 'smooth' });
      }
      if (feedbackId === 'signing-feedback') {
        $('prepare-sign').textContent = 'Lấy bản mô tả cần ký';
        $(feedbackId).scrollIntoView({ block: 'nearest', behavior: 'smooth' });
      }
      if (feedbackId === 'claim-feedback') $(feedbackId).scrollIntoView({ block: 'nearest', behavior: 'smooth' });
      activeFeedback = null;
    }
  }
  async function readers() {
    readerName = null;
    const result = await card('readers');
    const oracleReaders = result.readers.filter(name => /^Oracle Java Card PCSC Reader\b/i.test(name) || name === 'Oracle JCDK Simulator - ReleasePass web V3 (SDK socket)');
    if (oracleReaders.length === 1) readerName = oracleReaders[0];
    message(readerName ? 'Sẵn sàng kết nối thẻ Oracle.' : oracleReaders.length > 1
      ? 'Có nhiều đầu đọc Oracle. Chỉ bật một đầu đọc để kết nối.' : 'Chưa có đầu đọc Oracle.', readerName ? 'success' : 'error');
  }
  function setProfile(result) {
    const profile = result.profile;
    for (const [id, field] of Object.entries({ 'employee-code': 'employee_code', 'display-name': 'display_name',
      department: 'department', 'job-title': 'job_title', email: 'email' })) $(id).value = profile[field] || '';
    profileLoaded = true;
    text('profile-source', 'Nguồn: thẻ Oracle · Hồ sơ vừa được đọc trực tiếp qua APDU.');
  }
  async function readProfile() { setProfile(await card('profile')); }
  const dataForms = new Set(['profile-form', 'admin-profile-form', 'enroll-form']);
  const cardLimits = { 'display-name':128, 'employee-code':64, email:128, department:128, 'job-title':128,
    'admin-name':128, 'admin-employee':64, 'admin-email':128, 'admin-department':128, 'admin-title':128,
    'enroll-name':128, 'enroll-employee':64, 'enroll-email':128, 'enroll-department':128, 'enroll-title':128 };
  function fieldIssue(field, message) {
    const id = field.id + '-data-error'; $(id)?.remove();
    field.removeAttribute('aria-invalid'); field.removeAttribute('aria-describedby');
    if (!message) return;
    const error = document.createElement('span'); error.id=id; error.textContent=message;
    error.setAttribute('role','alert'); error.style.cssText='display:block;color:#b42318;font-size:13px;margin-top:4px';
    const label=field.closest('label');
    if(label){if(!field.hasAttribute('aria-label'))field.setAttribute('aria-label',label.textContent.trim());label.append(error);}
    else field.insertAdjacentElement('afterend',error);
    field.setAttribute('aria-invalid','true'); field.setAttribute('aria-describedby',id);
  }
  function dataIssue(field) {
    if(field.disabled || field.readOnly || field.type==='file')return '';
    const value=field.type==='password'?field.value:field.value.trim().normalize('NFC');
    if(field.required&&!value)return 'Vui lòng nhập hoặc chọn thông tin này.';
    if(!value)return '';
    if(field.type==='email'){
      const [local,domain,...extra]=value.split('@');
      if(extra.length||!domain||!domain.includes('.')||!local||local.length>64||local.startsWith('.')||local.endsWith('.')||local.includes('..')
        ||!/^[A-Za-z0-9!#$%&'*+/=?^_`{|}~.-]+$/.test(local)
        ||!domain.split('.').every(part=>/^[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?$/.test(part)))return 'Email không hợp lệ, ví dụ ten@congty.vn.';
    }
    if(field.minLength>0&&value.length<field.minLength)return `Nhập ít nhất ${field.minLength} ký tự.`;
    if(field.maxLength>0&&value.length>field.maxLength)return `Tối đa ${field.maxLength} ký tự.`;
    if(field.validity.patternMismatch)return field.type==='password'?'PIN phải đúng 6 chữ số.':'Dữ liệu chưa đúng định dạng.';
    if(cardLimits[field.id]&&new TextEncoder().encode(value).length>cardLimits[field.id])return `Tối đa ${cardLimits[field.id]} byte UTF-8 khi ghi lên thẻ.`;
    if(cardLimits[field.id]&&[...value].some(c=>c.codePointAt(0)<32||c.codePointAt(0)===127||/[\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff]/u.test(c)))return 'Không dùng ký tự điều khiển hoặc ký tự ẩn.';
    if(['admin-employee','enroll-employee'].includes(field.id)&&!/^[A-Za-z0-9][A-Za-z0-9._/-]*$/.test(value))return 'Mã nhân viên chỉ gồm chữ không dấu, số và dấu . _ / -.';
    return '';
  }
  function validateDataForm(id) {
    if(!dataForms.has(id))return true;
    let first;
    for(const field of $(id).querySelectorAll('input,select,textarea')){
      const message=dataIssue(field);fieldIssue(field,message);if(message)first??=field;
      if(!message&&cardLimits[field.id]&&!field.readOnly)field.value=field.value.trim().normalize('NFC');
    }
    first?.focus();return !first;
  }
  document.addEventListener('invalid',event=>{
    const field=event.target;if(!dataForms.has(field.form?.id))return;
    event.preventDefault();fieldIssue(field,dataIssue(field)||'Kiểm tra lại thông tin này.');field.focus();
  },true);
  document.addEventListener('input',event=>{const field=event.target;if(dataForms.has(field.form?.id))fieldIssue(field,'');});
  function submit(id, action) {
    $(id).addEventListener('submit', event => {
      event.preventDefault(); if(!validateDataForm(id))return; void run(action, id === 'enroll-form' ? 'enroll-feedback'
        : id === 'change-form' ? 'pin-feedback' : null);
    });
  }
  const enrollmentLabels = { 'enroll-owner': 'Chủ thẻ', 'enroll-name': 'Họ tên chủ thẻ',
    'enroll-employee': 'Mã nhân viên', 'enroll-email': 'Email ban đầu',
    'enroll-pin': 'PIN ban đầu (đúng 6 số)', 'enroll-confirm': 'Nhập lại PIN (đúng 6 số)' };
  let validationQueued = false;
  $('enroll-form').addEventListener('invalid', () => {
    if (validationQueued) return;
    validationQueued = true;
    queueMicrotask(() => {
      validationQueued = false;
      const invalid = [...$('enroll-form').querySelectorAll('input,select')]
        .filter(field => field.willValidate && !field.validity.valid)
        .map(field => enrollmentLabels[field.id] || 'Thông tin bắt buộc');
      feedback('enroll-feedback', `Chưa gửi yêu cầu cấp thẻ. Vui lòng kiểm tra: ${invalid.join(', ')}.`, 'error');
    });
  }, true);
  $('enroll-form').addEventListener('input', () => {
    if (!busy) { $('enroll-feedback').hidden = true; $('enroll-feedback').textContent = ''; }
  });
  const pinLabels = { 'old-pin': 'PIN cũ', 'new-pin': 'PIN mới (đúng 6 số)', 'confirm-pin': 'Nhập lại PIN mới (đúng 6 số)' };
  let pinValidationQueued = false;
  $('change-form').addEventListener('invalid', () => {
    if (pinValidationQueued) return;
    pinValidationQueued = true;
    queueMicrotask(() => {
      pinValidationQueued = false;
      const invalid = [...$('change-form').querySelectorAll('input')]
        .filter(field => field.willValidate && !field.validity.valid).map(field => pinLabels[field.id]);
      feedback('pin-feedback', `Chưa gửi yêu cầu đổi PIN. Vui lòng kiểm tra: ${invalid.join(', ')}.`, 'error');
    });
  }, true);
  $('change-form').addEventListener('input', () => {
    if (!busy) { $('pin-feedback').hidden = true; $('pin-feedback').textContent = ''; }
  });
  const click = (id, action, feedbackId = null) => $(id).addEventListener('click', () => void run(action, feedbackId));
  async function initializeAccount(result) {
    user = result.user;
    ownerDirectory = []; observedSlots.clear();
    pinNeedsReconnect = false; $('pin-feedback').hidden = true; $('pin-feedback').textContent = '';
    clearAdminDraft();
    loadedRequest = null; loadedJob = null; challenge = null;
    text('request-preview', 'Chưa chọn yêu cầu.'); text('descriptor', 'Chưa có bản mô tả ký.');
    text('job-preview', 'Chưa chọn lượt triển khai.');
    text('account', `${user.username} · ${user.is_admin ? 'Admin' : isApprover() ? 'Approver' : 'Developer'}`);
    text('provider', `${result.provider.provider} · ${result.provider.transport}`);
    clearCard(); trace.length = 0; addTrace([]);
    if (user.is_admin) {
      ownerDirectory = await api('users/list?all_accounts=true');
      await refreshSlots();
      const users = await api('users/list'); $('enroll-owner').replaceChildren();
      for (const owner of users.filter(u => u.active)) {
        const option = document.createElement('option'); option.value = owner.id; option.textContent = owner.username;
        $('enroll-owner').append(option);
      }
    }
    if (isCardholder() || user.is_admin) await readers();
    else message('Đã đăng nhập Approver. Xem lượt triển khai rồi bấm chạy cài.', 'success');
  }
  submit('login-form', async () => {
    const password = $('password').value; $('password').value = '';
    const result = await api('login', 'POST', { username: $('username').value.trim(), password });
    token = result.token; borrowedSession = false;
    await initializeAccount(result);
  });
  click('refresh-readers', readers);
  function showSlots(result, selected) {
    slots = result;
    $('virtual-card-select').replaceChildren();
    for (const slot of result.slots.filter(item => item.status === 'READY')) {
      const option = document.createElement('option'); option.value = slot.id;
      const observed = observedSlots.get(slot.id);
      option.textContent = slot.name + (!observed ? ' · Chưa đọc danh tính'
        : observed.personalized ? ` · Chủ thẻ: ${ownerName(observed.user_id)} · Đã cấp` : ' · Chưa cấp')
        + (slot.id === result.active ? ' · Đang trong đầu đọc' : '');
      $('virtual-card-select').append(option);
    }
    $('virtual-card-select').value = selected || result.active;
    const active = result.slots.find(slot => slot.id === result.active);
    text('virtual-card-status', active ? `Đang dùng: ${active.name}. Ảnh thẻ: ${active.image}` : 'Chưa chọn thẻ.');
  }
  async function refreshSlots() {
    try { showSlots(await api('virtual-cards/list')); }
    catch (error) {
      if (error.code !== 'VIRTUAL_CARDS_UNAVAILABLE') throw error;
      slots = null; text('virtual-card-status', error.message);
    }
  }
  click('refresh-cards', refreshSlots);
  $('virtual-card-select').addEventListener('change', paint);
  submit('create-card-form', async () => {
    const name = $('new-card-name').value.trim();
    if (!name) throw new Error('Nhập tên thẻ giả lập.');
    if (createName !== name || !createOperation) { createName = name; createOperation = crypto.randomUUID(); }
    const result = await api('virtual-cards/create', 'POST', { operation_id: createOperation, name });
    showSlots(result, createOperation); createOperation = null; createName = null;
    $('new-card-name').value = '';
    message('Đã tạo thẻ Oracle trống riêng. Bấm “Dùng thẻ này” rồi cấp chủ thẻ và PIN 6 số bên dưới.', 'success');
  });
  click('select-card', async () => {
    const result = await api('virtual-cards/select', 'POST', { slot_id: $('virtual-card-select').value });
    clearCard(); clearAdminDraft(); clearPasswords(); showSlots(result); await readers();
    $('enroll-feedback').hidden = true; $('enroll-feedback').textContent = '';
    info = await card('connect', 'POST', { reader: readerName });
    message(info.personalized ? 'Đã chuyển sang thẻ đã cấp. Dữ liệu cũ được giữ nguyên.' : 'Đã kết nối thẻ mới chưa có chủ. Chọn chủ thẻ và tạo PIN 6 số bên dưới.', 'success');
  });
  async function connectCard() {
    // A cardholder always opens their own Oracle image; Admin keeps the selected virtual card.
    clearCard();
    const reader = () => card('connect', 'POST', { reader: readerName });
    // Single-image bridges (no virtual cards) have only the one card in the reader.
    info = user.is_admin ? await reader() : await api('connection/connect', 'POST', {})
      .catch((error) => { if (error.code === 'VIRTUAL_CARDS_UNAVAILABLE') return reader(); throw error; });
    pinNeedsReconnect = false; $('pin-feedback').hidden = true; $('pin-feedback').textContent = '';
    if (info.personalized && info.user_id !== user.id && !user.is_admin)
      message('Thẻ không thuộc tài khoản này. Các thao tác PIN đã bị khóa trên giao diện.', 'error');
    else message('Đã kết nối applet Oracle. ' + (info.personalized ? 'Nhập PIN để xác thực.' : 'Admin có thể cấp thẻ và tạo PIN ban đầu.'), 'success');
  }
  click('connect', connectCard);
  click('read-status', async () => {
    info = await card('session'); verified = !!info.backend_authenticated;
    message('Đã đọc trạng thái trực tiếp từ thẻ.', 'success');
  });
  click('disconnect', async () => { await card('disconnect', 'POST', {}); clearCard(); clearPasswords(); message('Đã ngắt kết nối. Dữ liệu lưu bền vẫn nằm trên thẻ.'); });
  submit('pin-form', async () => {
    const pin = $('pin').value; $('pin').value = '';
    const result = await card('verify-pin', 'POST', { pin });
    info = await card('session'); verified = !!result.verified;
    if (verified) { await readProfile(); message('Xác thực PIN thành công. Hồ sơ đã được đọc từ thẻ.', 'success'); }
    else message('PIN đúng nhưng đã đến kỳ đổi PIN. Hãy mở tab Đổi PIN để tiếp tục.');
  });
  click('read-profile', async () => { await readProfile(); message('Đã đọc hồ sơ từ thẻ Oracle.', 'success'); });
  submit('profile-form', async () => {
    const profile = { email: $('email').value };
    for (const value of Object.values(profile)) if (new TextEncoder().encode(value).length > 128)
      throw new Error('Mỗi trường hồ sơ tối đa 128 byte UTF-8. Hãy rút ngắn nội dung.');
    setProfile(await card('profile', 'POST', profile));
    message('Đã lưu và đọc lại hồ sơ từ thẻ Oracle thành công.', 'success');
  });
  click('sync-profile', async () => { await card('profile/sync', 'POST', {}); message('Đã đồng bộ bản hồ sơ trên thẻ lên web quản lý. Tải lại trang Hồ sơ để xem.', 'success'); });
  submit('change-form', async () => {
    const oldPin = $('old-pin').value, newPin = $('new-pin').value, confirmation = $('confirm-pin').value;
    $('old-pin').value = ''; $('new-pin').value = ''; $('confirm-pin').value = '';
    if (newPin !== confirmation) throw new Error('Hai lần nhập PIN mới chưa trùng nhau.');
    if (!/^[0-9]{6}$/.test(newPin)) throw new Error('PIN mới phải đúng 6 chữ số.');
    if (newPin === oldPin) throw new Error('PIN mới phải khác PIN cũ.');
    try {
      await card('change-pin', 'POST', { old_pin: oldPin, new_pin: newPin });
      pinNeedsReconnect = true;
    } catch (error) {
      if (error.code === 'PIN_CHANGED_SYNC_REQUIRED') pinNeedsReconnect = true;
      throw error;
    }
    clearCard(); message('Đổi PIN và mã hóa lại dữ liệu thành công. Kết nối lại rồi xác thực bằng PIN MỚI.', 'success');
  });
  click('archive', async () => {
    const result = await card('receipts/archive', 'POST', {});
    message(`Đã lưu an toàn và giải phóng ${result.archived} biên nhận trên thẻ. Bộ đếm không bị đặt lại.`, 'success');
  });
  click('read-photo', async () => {
    const result = await card('profile/photo');
    if (!result.has_photo) { $('photo').hidden = true; message('Thẻ chưa có ảnh hồ sơ.'); return; }
    $('photo').src = `data:${result.mime_type};base64,${result.image_base64}`;
    $('photo').hidden = false; message('Đã đọc ảnh trực tiếp từ thẻ.', 'success');
  });
  const preparedPhotos = new WeakMap();
  async function photoPayload(blob, mimeType) {
    const bytes = new Uint8Array(await blob.arrayBuffer());
    return { mime_type: mimeType, image_base64: btoa(String.fromCharCode(...bytes)) };
  }
  function canvasBlob(canvas, type, quality) {
    return new Promise((resolve, reject) => canvas.toBlob(blob => {
      if (blob && blob.size > 0) resolve(blob);
      else reject(new Error('Không xử lý được ảnh. Hãy chọn một ảnh PNG/JPEG khác.'));
    }, type, quality));
  }
  async function preparePhoto(file) {
    if (file.size < 1) throw new Error('Ảnh phải có dung lượng lớn hơn 0.');
    const signature = new Uint8Array(await file.slice(0, 12).arrayBuffer());
    const png = [137, 80, 78, 71, 13, 10, 26, 10].every((byte, index) => signature[index] === byte);
    const jpeg = signature[0] === 255 && signature[1] === 216 && signature[2] === 255;
    if (!png && !jpeg) throw new Error('Chọn ảnh PNG hoặc JPEG hợp lệ.');
    let bitmap;
    try { bitmap = await createImageBitmap(file); }
    catch { throw new Error('Không đọc được nội dung ảnh. Hãy chọn ảnh PNG/JPEG khác.'); }
    try {
      // The original upload has no byte limit. Only the locally prepared copy
      // must fit the existing encrypted card record; original files stay intact.
      if (file.size <= 32000 && bitmap.width <= 256 && bitmap.height <= 256)
        return photoPayload(file, png ? 'image/png' : 'image/jpeg');
      const canvas = document.createElement('canvas');
      const draw = (edge, opaque) => {
        const scale = Math.min(1, edge / Math.max(bitmap.width, bitmap.height));
        canvas.width = Math.max(1, Math.round(bitmap.width * scale));
        canvas.height = Math.max(1, Math.round(bitmap.height * scale));
        const context = canvas.getContext('2d');
        if (!context) throw new Error('Trình duyệt chưa xử lý được ảnh.');
        if (opaque) { context.fillStyle = '#fff'; context.fillRect(0, 0, canvas.width, canvas.height); }
        context.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
      };
      draw(256, false);
      const compactPng = await canvasBlob(canvas, 'image/png');
      if (compactPng.size <= 32000) return photoPayload(compactPng, 'image/png');
      for (const edge of [256, 192, 128, 96, 64]) {
        draw(edge, true);
        for (const quality of [0.85, 0.7, 0.55]) {
          const compact = await canvasBlob(canvas, 'image/jpeg', quality);
          if (compact.size <= 32000) return photoPayload(compact, 'image/jpeg');
        }
      }
      throw new Error('Không tối ưu được ảnh này. Hãy chọn ảnh PNG/JPEG khác.');
    } finally { bitmap.close(); }
  }
  async function selectedPhoto(id) {
    const file = $(id).files[0];
    if (!file) return null;
    if (!preparedPhotos.has(file)) preparedPhotos.set(file, preparePhoto(file).catch(error => {
      preparedPhotos.delete(file); throw error;
    }));
    return preparedPhotos.get(file);
  }
  for (const [fileId, previewId] of [['enroll-photo', 'enroll-photo-preview'], ['admin-photo', 'admin-photo-preview']]) {
    $(fileId).addEventListener('change', () => { void run(async () => {
      const photo = await selectedPhoto(fileId);
      $(previewId).hidden = !photo;
      if (photo) $(previewId).src = `data:${photo.mime_type};base64,${photo.image_base64}`;
      else $(previewId).removeAttribute('src');
      message(photo ? 'Đã chọn ảnh. Kiểm tra ảnh trước khi lưu.' : 'Không chọn ảnh mới.');
    }); });
  }
  function adminFields(result) {
    adminDraft = result;
    for (const [id, field] of Object.entries({ 'admin-employee': 'employee_code', 'admin-name': 'display_name',
      'admin-department': 'department', 'admin-title': 'job_title', 'admin-email': 'email' })) $(id).value = result.profile[field] || '';
    $('admin-photo').value = '';
    $('admin-photo-preview').hidden = !result.photo;
    if (result.photo) $('admin-photo-preview').src = `data:${result.photo.mime_type};base64,${result.photo.image_base64}`;
    else $('admin-photo-preview').removeAttribute('src');
    text('admin-profile-status', `Đã đọc trực tiếp từ thẻ ${result.card_id}. Phiên bản hồ sơ hệ thống: ${result.profile_version}.`);
  }
  submit('admin-read-form', async () => {
    const pin = $('admin-read-pin').value; $('admin-read-pin').value = '';
    info = await card('connect', 'POST', { reader: readerName });
    try { const result = await card('admin/profile/read', 'POST', { pin }); adminFields(result);
      message('Đã xác thực chủ thẻ và đọc hồ sơ/ảnh. Admin sửa nội dung, chủ thẻ nhập lại PIN để ghi.', 'success');
    } finally { clearCard(); }
  });
  submit('admin-profile-form', async () => {
    if (!adminDraft) throw new Error('Xác thực chủ thẻ và đọc hồ sơ trước.');
    const pin = $('admin-write-pin').value; $('admin-write-pin').value = '';
    const body = { pin, card_id: adminDraft.card_id, expected_version: adminDraft.profile_version,
      reason: $('admin-reason').value.trim(), photo: await selectedPhoto('admin-photo'), profile: {
        employee_code: $('admin-employee').value, display_name: $('admin-name').value,
        department: $('admin-department').value, job_title: $('admin-title').value, email: $('admin-email').value } };
    info = await card('connect', 'POST', { reader: readerName });
    try { adminFields(await card('admin/profile', 'POST', body));
      message('Đã ghi, đọc lại hồ sơ/ảnh trên thẻ và đồng bộ lên hệ thống. PIN không được gửi tới backend.', 'success');
    } finally { clearCard(); }
  });
  click('prepare-sign', async () => {
    if (!$('comparison-ack').checked) throw new Error('Hãy xác nhận đã kiểm tra bản APK và thông tin so sánh.');
    challenge = null; $('sign-ack').checked = false; $('sign-pin').value = '';
    const result = await api('signing/prepare', 'POST', { request_id: loadedRequest.release.id,
      revision: loadedRequest.release.revision, comparison_version: loadedRequest.comparison.comparison_version,
      comparison_ack: true });
    challenge = result.challenge; $('sign-ack').checked = false;
    text('descriptor', JSON.stringify({ decision: challenge.descriptor, descriptor_hex: result.descriptor.descriptor_hex }, null, 2));
    message('Đã có bản mô tả cần ký. Kiểm tra lại, xác nhận và nhập PIN.');
  }, 'signing-feedback');
  submit('sign-form', async () => {
    const pin = $('sign-pin').value; $('sign-pin').value = '';
    if (!challenge || !$('sign-ack').checked) throw new Error('Hãy xác nhận bản mô tả trước khi ký.');
    const result = await card('decisions/sign', 'POST', { challenge_id: challenge.id, pin });
    if (!result.backend_accepted) throw new Error('Chưa nhận được xác nhận chữ ký từ backend. Kiểm tra lại yêu cầu.');
    challenge = null;
    message('Thẻ đã ký và backend đã xác minh chữ ký. Quay lại web để xem yêu cầu Đã duyệt.', 'success');
  });
  submit('enroll-form', async () => {
    const pin = $('enroll-pin').value, confirmation = $('enroll-confirm').value;
    $('enroll-pin').value = ''; $('enroll-confirm').value = '';
    if (pin !== confirmation) throw new Error('Hai lần nhập PIN ban đầu chưa trùng nhau.');
    if (!info || info.personalized) throw new Error('Chỉ cấp được khi đang kết nối thẻ chưa cá nhân hóa.');
    const photo = await selectedPhoto('enroll-photo');
    const recipient = $('enroll-owner').selectedOptions[0]?.textContent || 'chủ thẻ';
    const prepared = await card('enrollments/prepare', 'POST', { user_id: $('enroll-owner').value });
    const result = await card('enrollments/personalize', 'POST', { enrollment_id: prepared.id, pin, photo, profile: {
      employee_code: $('enroll-employee').value, display_name: $('enroll-name').value,
      email: $('enroll-email').value, department: $('enroll-department').value, job_title: $('enroll-title').value } });
    clearCard();
    if (photo && !result.photo_stored) {
      message('Thẻ đã cấp và PIN đã tạo; ảnh chưa lưu thành công. Dùng mục Admin cập nhật hồ sơ/ảnh bên dưới để hoàn tất, không cấp lại thẻ.', 'error');
    } else {
      message(`Cấp thẻ thành công cho ${recipient}. Card ID: ${result.id}. ` +
        (photo ? 'Đã tạo PIN, ghi hồ sơ và ảnh trên thẻ; ảnh đã đồng bộ lên web.' : 'Đã tạo PIN và ghi hồ sơ trên thẻ. Chủ thẻ đăng nhập để sử dụng.'), 'success');
      $('enroll-photo').value = ''; $('enroll-photo-preview').hidden = true; $('enroll-photo-preview').removeAttribute('src');
    }
  });
  click('sync-control', async () => {
    const result = await card('control/sync', 'POST', {});
    message(result.persisted_on_card ? 'Đã ghi trạng thái thu hồi bền vững vào thẻ.'
      : 'Thẻ đang hoạt động; không có trạng thái thu hồi cần ghi.', 'success');
  });
  submit('job-form', async () => {
    loadedJob = await api('runner/' + encodeURIComponent($('deployment-id').value.trim()));
    $('run-ack').checked = false; text('job-preview', JSON.stringify(loadedJob, null, 2));
    message('Đã tải lượt triển khai. Kiểm tra thiết bị và xác nhận trước khi cài.');
  });
  submit('revoke-prepare-form', async () => {
    const result = await api('revocation/prepare', 'POST', { approval_id: $('approval-id').value.trim(),
      reason: $('revoke-reason').value.trim() });
    revocation = result.challenge; $('revoke-ack').checked = false;
    text('revoke-descriptor', JSON.stringify(result, null, 2));
    message('Kiểm tra bản mô tả hủy duyệt rồi nhập PIN để ký.');
  });
  submit('revoke-form', async () => {
    const pin = $('revoke-pin').value; $('revoke-pin').value = '';
    if (!revocation || !$('revoke-ack').checked) throw new Error('Hãy kiểm tra và xác nhận lượt cần hủy.');
    const result = await card('decisions/sign', 'POST', { challenge_id: revocation.id, pin });
    if (!result.backend_accepted) throw new Error('Chưa nhận được xác nhận chữ ký hủy từ backend.');
    revocation = null; message('Đã ký hủy lượt duyệt bằng thẻ Oracle. ', 'success');
  });
  $('deployment-id').addEventListener('input', () => { loadedJob = null; paint(); });
  click('run-job', async () => {
    if (!loadedJob || !$('run-ack').checked) throw new Error('Hãy kiểm tra và xác nhận lượt triển khai.');
    text('run-result', 'Đang kiểm tra bằng chứng và cài lên Emulator. Giữ trang mở cho đến khi có kết quả.');
    const id = loadedJob.id;
    try {
      const result = await api('runner/' + encodeURIComponent(id) + '/run', 'POST', {});
      text('run-result', JSON.stringify(result, null, 2));
      loadedJob = await api('runner/' + encodeURIComponent(id));
      text('job-preview', JSON.stringify(loadedJob, null, 2));
      message(result.status === 'SUCCEEDED' ? 'Đã cài APK thành công và kiểm tra lại SHA-256 trên Emulator.'
        : 'Runner đã trả kết quả. Kiểm tra trạng thái triển khai để đối soát.', result.status === 'SUCCEEDED' ? 'success' : 'error');
    } catch (error) { loadedJob = null; throw error; }
  });
  async function logout() {
    try { if (token) await api(borrowedSession ? 'release' : 'logout', 'POST', {}); }
    finally {
      token = null; user = null; clearCard(); clearAdminDraft(); clearPasswords(); trace.length = 0; addTrace([]);
      loadedRequest = null; challenge = null; text('request-preview', 'Chưa chọn yêu cầu.');
      text('descriptor', 'Chưa có bản mô tả ký.'); message('Đã đăng xuất và kết thúc phiên thao tác thẻ.');
    }
  }
  click('logout', logout);
  $('clear-trace').addEventListener('click', () => { trace.length = 0; addTrace([]); });
  window.addEventListener('pagehide', () => {
    if (token && !busy && !borrowedSession) void fetch('/card-console/logout', { method: 'POST', keepalive: true,
      credentials: 'omit', headers: { Authorization: 'Bearer ' + token } }).catch(() => {});
    token = null; clearPasswords();
  });
  for (const [parameter, field] of [['request_id', 'request-id'], ['deployment_id', 'deployment-id'], ['approval_id', 'approval-id']]) {
    const value = handoff.get(parameter);
    if (/^[0-9a-f-]{36}$/i.test(value || '')) $(field).value = value;
  }
  history.replaceState(null, '', location.pathname + (pinView ? '#view=pin' : ''));
  if (window.parent !== window) {
    document.body.classList.add('embedded');
    message('Đang nhận phiên đăng nhập từ web ReleasePass…');
    const parents = ['http://127.0.0.1:5173', 'http://localhost:5173'];
    window.addEventListener('message', event => {
      if (!parents.includes(event.origin) || event.source !== window.parent
        || event.data?.type !== 'releasepass-local-session' || typeof event.data.token !== 'string'
        || !event.data.token || token || busy) return;
      token = event.data.token; borrowedSession = true; embeddingOrigin = event.origin;
      void run(async () => initializeAccount(await api('auth/context')));
    });
    for (const origin of parents) window.parent.postMessage({ type: 'releasepass-console-ready' }, origin);
    new ResizeObserver(() => {
      if (embeddingOrigin) window.parent.postMessage({ type: 'releasepass-console-size',
        height: document.body.scrollHeight + 30 }, embeddingOrigin);
    }).observe(document.body);
  }
  paint();
})();
