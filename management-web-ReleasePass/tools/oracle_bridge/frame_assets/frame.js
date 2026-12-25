'use strict';
(() => {
  const flow = location.pathname.split('/').pop(), op = new URLSearchParams(location.search).get('op');
  const $ = id => document.getElementById(id);
  const titles = {connect:'Đọc dữ liệu trên thẻ',enroll:'Tạo PIN và cấp thẻ',sign:'Ký duyệt bằng thẻ','revoke-approval':'Ký hủy duyệt','reset-pin':'Đặt lại PIN trên cùng thẻ','change-pin':'Đổi PIN trên thẻ','profile-consent':'Xác nhận cập nhật hồ sơ',deploy:'Cài APK đã duyệt lên thiết bị'};
  let token, parentOrigin, readerName, busy = false, connected = false, enrollment, initialPinRequired = false;
  const compactPin = flow === 'change-pin' || flow === 'reset-pin';
  const unlockOnly = flow === 'unlock-pin';
  if(unlockOnly) document.body.classList.add('unlock-pin');
  const compact = new URLSearchParams(location.search).get('presentation') === 'compact';
  if(compact) {
    document.body.classList.add('compact');
    document.querySelector('.frame-heading').hidden=true;
    document.querySelector('.reader-section').hidden=true;
  }
  const developerSubmission = flow === 'submit-release';
  const compactSigning = compact && ['sign','revoke-approval','submit-release'].includes(flow);
  let signingContext, signingUserId, pinBlocked = false, operationDone = false;
  if(compactSigning) {
    document.body.classList.add('signing');
    document.querySelector('.frame-actions').hidden=true;
    $('toggle-pin').hidden=false;
    $('sign-submit').append($('submit'));
    if(developerSubmission){$('back').hidden=true;$('reject').hidden=true;}
  }
  function clearPins() {
    for(const id of ['pin','old','confirm']) $(id).value='';
    $('pin').type='password';
    $('toggle-pin').setAttribute('aria-label','Hiện PIN');
    $('toggle-pin').setAttribute('aria-pressed','false');
    $('eye-open').hidden=false;$('eye-closed').hidden=true;
  }
  $('toggle-pin').onclick=()=>{
    const reveal=$('pin').type==='password';
    $('pin').type=reveal?'text':'password';
    $('toggle-pin').setAttribute('aria-label',reveal?'Ẩn PIN':'Hiện PIN');
    $('toggle-pin').setAttribute('aria-pressed',String(reveal));
    $('eye-open').hidden=reveal;$('eye-closed').hidden=!reveal;
    $('pin').focus();
  };
  function requestAction(action) {
    if(busy || !token || !parentOrigin || !compactSigning) return;
    clearPins();
    parent.postMessage({type:'releasepass.bridge.action',version:1,flow,operation_id:op,action},parentOrigin);
  }
  $('back').onclick=()=>requestAction('back');
  $('reject').onclick=()=>requestAction('reject');
  const connectionOnly = flow === 'connect' && new URLSearchParams(location.search).get('purpose') === 'connection';
  if(compactPin) {
    document.body.classList.add('change-pin');
    $('pin-label').firstChild.textContent='PIN mới · 6 chữ số';
    $('confirm-label').firstChild.textContent='Nhập lại PIN mới';
    document.querySelector('.frame-heading').hidden = true;
    document.querySelector('.reader-section').hidden = true;
    document.querySelector('.frame-actions').hidden = true;
  }
  $('title').textContent = titles[flow] || 'Oracle';
  if(unlockOnly) $('title').textContent='Mở khóa thẻ';
  function emit(status, extra = {}) {
    const message = {type:'releasepass.bridge',version:1,flow,operation_id:op,status,...extra};
    if(parentOrigin) parent.postMessage(message,parentOrigin);
    else for(const origin of ['http://127.0.0.1:5173','http://localhost:5173']) parent.postMessage(message,origin);
  }
  function status(text){$('status').textContent=text;$('status').hidden=!text;}
  async function api(path, body, method = body === undefined ? 'GET' : 'POST') {
    const response = await fetch('/card-console/'+path,{method,headers:{Authorization:'Bearer '+token,...(body===undefined?{}:{'Content-Type':'application/json'})},body:body===undefined?undefined:JSON.stringify(body),credentials:'omit',redirect:'error',cache:'no-store'});
    const data = await response.json();
    if(!response.ok){const error=data.result?.detail||data.detail||data.error||{};const failure=new Error(error.code||'BACKEND_UNAVAILABLE');if(Number.isInteger(error.retries))failure.retries=error.retries;throw failure;}
    return Object.hasOwn(data,'result') ? data.result : data;
  }
  const card = (path,body) => api('bridge/'+path,body);
  async function task(work) {
    if(busy)return;busy=true;
    for(const button of document.querySelectorAll('button'))button.disabled=true;
    try{await work();}catch(error){
      if(compactSigning && ['PIN_INVALID','CARD_BLOCKED','CARD_LOCKED'].includes(error.message)) {
        let info;try{info=await card('session');}catch{}
        const retries=Number.isInteger(info?.retries)?info.retries:error.retries;
        pinBlocked=retries===0 || ['CARD_BLOCKED','CARD_LOCKED'].includes(error.message);
        status(pinBlocked?'Thẻ đã khóa do nhập sai PIN 3 lần. Gửi yêu cầu mở khóa thẻ để tiếp tục.':Number.isInteger(retries)?'PIN không đúng. Còn '+retries+' lần thử.':'PIN không đúng. Vui lòng thử lại.');
        if(info) emit('card_connected',{card_id:info.card_id,owner_user_id:info.user_id,card_state:pinBlocked?'locked':'issued',pin_retries_remaining:retries,...(pinBlocked?{error_code:'CARD_LOCKED'}:{})});
      }else {
        status(error.message==='PIN_FORMAT_INVALID'?'PIN phải gồm đúng 6 chữ số.':error.message==='CARD_OWNER_MISMATCH'?'Thẻ đang kết nối không thuộc tài khoản này. Về Thẻ của tôi để chọn đúng thẻ.':error.message==='PIN_RECOVERY_UNSUPPORTED'?'Thẻ này dùng applet cũ, chưa hỗ trợ khôi phục PIN. Dữ liệu thẻ chưa bị thay đổi.':error.message==='PIN_REUSED'?'PIN mới không được trùng PIN hiện tại hoặc PIN liền trước.':error instanceof TypeError?'Mất kết nối với dịch vụ thẻ nên chưa rõ kết quả. Tải lại trang để xem trạng thái trước khi thử lại.':'Chưa hoàn tất: '+error.message+'. Kiểm tra thẻ và trạng thái trên web trước khi thử lại.');
        if(developerSubmission && error.message!=='PIN_FORMAT_INVALID'){operationDone=true;emit(['BACKEND_UNAVAILABLE','Failed to fetch'].includes(error.message)?'unknown':'failed',{error_code:error.message});}
        else if(connectionOnly || (compactSigning && ['CARD_OWNER_MISMATCH','CHALLENGE_EXPIRED','COMPARISON_STALE','VERSION_CONFLICT','APPROVAL_GROUP_INVALID','NOT_CONNECTED','BRIDGE_SESSION_MISMATCH'].includes(error.message)))emit('failed',{error_code:error.message});
      }
    }finally{
      busy=false;for(const button of document.querySelectorAll('button'))button.disabled=false;
      clearPins();
      if(compactSigning){$('submit').disabled=pinBlocked||operationDone;$('pin').disabled=pinBlocked||operationDone;$('back').disabled=operationDone;$('reject').disabled=operationDone;}
    }
  }
  async function slots() {
    const data = await api('virtual-cards/list');$('slots').hidden=false;$('slot').replaceChildren();
    for(const slot of data.slots){const option=new Option(slot.name+(slot.id===data.active?' · trong đầu đọc':''),slot.id);option.selected=slot.id===data.active;$('slot').add(option);}
  }
  async function initialize() {
    const session = await api('auth/context');
    signingUserId=session.user.id;
    if(connectionOnly){await showConnected(await api('connection/connect',{card_id:op}));return;}
    if(flow==='change-pin' && session.user.card_activation_required){initialPinRequired=true;await showConnected(await api('connection/connect',{card_id:op}));$('old').placeholder='111111';$('old-label').hidden=false;$('old-label').firstChild.textContent='PIN hiện tại · mặc định 111111';return;}
    if(['sign','revoke-approval','profile-consent','submit-release'].includes(flow)){
      const context=await api('context/'+flow+'/'+op);
      signingContext=context;
      $('identity').textContent=JSON.stringify(context,null,2);
    }
    if(flow==='deploy'){
      const job=await api('runner/'+op);$('identity').textContent='Thiết bị: '+job.device_id+'\nTrạng thái: '+job.status;
      document.querySelector('.reader-section').hidden=true;$('pin-label').hidden=true;$('form').hidden=false;$('submit').textContent='Kiểm tra bằng chứng và cài APK';return;
    }
    if(flow==='reset-pin') { const context = await api('pin-reset-context/'+op); window.recoveryCardId=context.card_id; window.recoveryResume=context.resume_only; if(!session.user.is_admin){await showConnected(await api('connection/connect',{card_id:context.card_id}));return;} }
    if(unlockOnly) {
      const context=await api('pin-unlock-context/'+op);
      window.unlockCardId=context.card_id;
      await showConnected(await api('connection/connect',{card_id:context.card_id}));return;
    }
    // First login: the system creates this account's own blank card (own simulator port).
    const selfEnroll=flow==='enroll'&&!session.user.is_admin;
    if(selfEnroll){status('Đang tạo thẻ của bạn…');await api('virtual-cards/mine',{});}
    const readers = await card('readers');
    // JCIDE readers may remain registered on the same laptop. These frames
    // operate Oracle cards and must never default to the first unrelated reader.
    const oracleReaders=(Array.isArray(readers)?readers:readers.readers||[]).filter(name=>/^Oracle Java Card PCSC Reader\b/i.test(name)||name==='Oracle JCDK Simulator - ReleasePass web V3 (SDK socket)');
    readerName=undefined;
    if(!oracleReaders.length)throw new Error('ORACLE_READER_NOT_FOUND');
    if(oracleReaders.length!==1)throw new Error('ORACLE_READER_AMBIGUOUS');
    readerName=oracleReaders[0];
    if(session.user.is_admin && ['connect','enroll'].includes(flow)) await slots();
    let existing;
    if(!selfEnroll) try { existing = await card('session'); } catch { /* No owned connection yet. */ }
    if(existing) await showConnected(existing);
    else if((['connect','reset-pin'].includes(flow)&&session.user.is_admin)||selfEnroll)await showConnected(await card('connect',{reader:readerName}));
    else status(compactPin?'Chưa kết nối thẻ. Về Thẻ của tôi để kết nối trước khi đổi PIN.':'Chưa kết nối thẻ. Về Thẻ của tôi để kết nối trước khi thao tác.');
  }
  window.addEventListener('message',event=>{
    if(event.source!==parent||!['http://127.0.0.1:5173','http://localhost:5173'].includes(event.origin))return;
    const m=event.data;
    if(!m||m.type!=='releasepass.bridge.authorize'||m.version!==1||m.flow!==flow||m.operation_id!==op||typeof m.token!=='string'||token)return;
    token=m.token;parentOrigin=event.origin;void task(initialize);
  });
  $('select').onclick=()=>task(async()=>{await api('virtual-cards/select',{slot_id:$('slot').value});connected=false;await slots();const available=await card('readers');const names=available.readers||available;readerName=names.find(name=>name.includes('Oracle'));if(!readerName)throw new Error('ORACLE_READER_NOT_FOUND');await showConnected(await card('connect',{reader:readerName}));});
  $('create').onclick=()=>task(async()=>{await api('virtual-cards/create',{operation_id:crypto.randomUUID(),name:$('name').value.trim()});await slots();status('Đã tạo thẻ trống. Chọn thẻ và bấm Dùng thẻ này.');});
  async function showConnected(info) {
    connected=true;
    readerName=info.reader_name||readerName;
    $('form').hidden=true;
    if(['change-pin'].includes(flow)&&info.card_id!==op)throw new Error('CARD_OWNER_MISMATCH');
    if(flow==='reset-pin' && info.card_id!==window.recoveryCardId) throw new Error('CARD_OWNER_MISMATCH');
    if(unlockOnly && info.card_id!==window.unlockCardId) throw new Error('CARD_OWNER_MISMATCH');
    const extra={card_state:!info.personalized?'blank':info.retries===0?'locked':'issued',pin_retries_remaining:info.retries,reader_name:readerName,...(info.personalized?{card_id:info.card_id,owner_user_id:info.user_id}:{})};
    $('identity').textContent=(info.personalized?'Card ID: '+info.card_id+'\nChủ thẻ: '+info.user_id:'Thẻ trống · chưa cấp')+'\n'+$('identity').textContent;emit('card_connected',extra);
    if(compactSigning) {
      if(info.card_id!==signingContext?.card_id || info.user_id!==signingUserId)throw new Error('CARD_OWNER_MISMATCH');
      pinBlocked=info.retries===0;
      if(pinBlocked)throw new Error('CARD_LOCKED');
      $('sign-actions').hidden=false;
    }
    if(connectionOnly)return;
    if(flow==='enroll'){
      enrollment=await card('enrollments/prepare-existing',{enrollment_id:op});
      if(info.personalized&&info.card_id!==enrollment.card_id)throw new Error('CARD_OWNER_MISMATCH');
      if(!enrollment.profile)throw new Error('ENROLLMENT_PROFILE_REQUIRED');
    }
    $('form').hidden=flow==='connect'&&(!info.personalized||info.card_id!==op);$('old-label').hidden=flow!=='change-pin';$('confirm-label').hidden=!['change-pin','reset-pin','enroll'].includes(flow);
    if(flow==='enroll' && enrollment?.initial_pin_required){$('pin-label').hidden=true;$('confirm-label').hidden=true;status('PIN ban đầu: 111111. Chủ thẻ phải đổi PIN khi đăng nhập.');}
    if(flow==='reset-pin' && window.recoveryResume){$('pin-label').hidden=true;$('confirm-label').hidden=true;}
    $('submit').textContent=flow==='reset-pin'?(window.recoveryResume?'Xác nhận kết quả khôi phục':'Đặt PIN mới'):flow==='enroll'?'Cấp thẻ và tạo PIN':flow==='change-pin'?'Đổi PIN':flow==='profile-consent'?'Đồng ý ghi hồ sơ lên thẻ':flow==='connect'?'Xác thực PIN và đọc thẻ':'Ký quyết định';
    status(flow==='reset-pin'?'Nhập PIN mới gồm đúng 6 chữ số.':compactPin?'Nhập PIN hiện tại và PIN mới gồm đúng 6 chữ số.':info.personalized?'Thẻ đang kết nối.':'Đã kết nối thẻ trống.');
    if(compactSigning)$('submit').textContent=developerSubmission?'Ký xác nhận và gửi duyệt':flow==='sign'?'Ký duyệt':'Ký hủy duyệt';
    if(compact)status('');
    if(unlockOnly){
      $('old-label').hidden=true;$('pin-label').hidden=true;$('confirm-label').hidden=true;
      document.querySelector('.pin-fields').hidden=true;
      $('unlock-summary').hidden=false;
      $('submit').textContent='Mở khóa và giữ PIN cũ';
    }
  }
  $('form').onsubmit=event=>event.preventDefault();
  $('form').onkeydown=event=>{if(event.key==='Enter' && event.target instanceof HTMLInputElement){event.preventDefault();$('submit').click();}};
  $('submit').onclick=event=>{event.preventDefault();void task(async()=>{
    if(flow==='deploy'){await api('runner/'+op+'/run',{});status('Đã nhận kết quả từ runner. Web sẽ đọc lại trạng thái triển khai.');emit('completed');return;}
    if(!connected)throw new Error('NOT_CONNECTED');
    if(unlockOnly){
      const result=await api('pin-unlock',{operation_id:op});
      if(!result.unlocked){status('Thẻ đang khóa lại. Gửi yêu cầu mở khóa mới để tiếp tục.');emit('failed',{error_code:'CARD_LOCKED',card_state:'locked',pin_retries_remaining:0});return;}
      await api('end-operation',{});
      status('Đã mở khóa thẻ. Tiếp tục dùng PIN cũ.');
      emit('completed',{card_id:result.card_id,pin_retries_remaining:result.pin_retries_remaining,card_state:'issued'});return;
    }
    const pin=flow==='enroll' && enrollment?.initial_pin_required?'111111':flow==='reset-pin' && window.recoveryResume?'000000':$('pin').value;
    if(!/^\d{6}$/.test(pin))throw new Error('PIN_FORMAT_INVALID');
    const oldPin=flow==='change-pin'?$('old').value||(initialPinRequired?'111111':''):'';
    if(flow==='change-pin'&&!/^\d{6}$/.test(oldPin))throw new Error('PIN_FORMAT_INVALID');
    if(!(flow==='enroll' && enrollment?.initial_pin_required)&&!(flow==='reset-pin' && window.recoveryResume)&&['enroll','change-pin','reset-pin'].includes(flow)&&pin!==$('confirm').value)throw new Error('PIN_CONFIRM_MISMATCH');
    if(flow==='reset-pin'){
      await api('pin-reset',{operation_id:op,pin,restart:!window.recoveryResume});
      await api('end-operation',{});status('Đã đặt PIN mới. Hồ sơ và ảnh được giữ nguyên.');emit('completed');return;
    }
    if(flow==='enroll'){
      const result=await card('enrollments/personalize',{enrollment_id:op,pin,profile:enrollment.profile,photo:enrollment.photo});
      if(result.photo_error)throw new Error('PHOTO_SYNC_REQUIRED');
    }else if(flow==='change-pin')await card('change-pin',{old_pin:oldPin,new_pin:pin});
    else if(flow==='profile-consent')await card('profile/change',{change_id:op,pin});
    else if(flow==='connect'){
      await card('verify-pin',{pin});const session=await card('session');const storage=await card('storage');
      emit('card_connected',{card_id:session.card_id,owner_user_id:session.user_id,card_state:'issued',pin_retries_remaining:session.retries,receipt_count:storage.receipt_count,reader_name:readerName});
      $('archive').hidden=false;status('Đã xác thực và đọc dữ liệu thẻ.');return;
    }
    else if(developerSubmission)await api('submissions/'+op+'/sign',{pin});
    else if(['sign','revoke-approval'].includes(flow))await card('decisions/sign',{challenge_id:op,pin});
    else throw new Error('OPERATION_NOT_ALLOWED');
    await api('end-operation',{});
    if(compactSigning)operationDone=true;
    status('Thao tác đã hoàn tất. Kết nối thẻ vẫn được giữ.');emit('completed');
  });};
  $('archive').onclick=()=>task(async()=>{
    if(flow!=='connect'||!connected)throw new Error('NOT_CONNECTED');
    await card('receipts/archive',{});const session=await card('session');const storage=await card('storage');
    status('Biên nhận đã được xác minh, lưu bền trên backend và ACK trên thẻ.');
    await api('end-operation',{});
    emit('completed',{card_id:session.card_id,owner_user_id:session.user_id,receipt_count:storage.receipt_count});
  });
  window.addEventListener('pagehide',()=>{
    // Navigation does not own the reader lifetime. The login-scoped session
    // frame releases it on logout; PIN authorization still has its own TTL.
    clearPins();
    token=null;
  });
  new ResizeObserver(() => {
    if(parentOrigin) parent.postMessage({type:'releasepass.bridge.resize',version:1,flow,operation_id:op,height:Math.ceil(document.querySelector('main').getBoundingClientRect().height)+2},parentOrigin);
  }).observe(document.querySelector('main'));
  emit('ready');
})();
