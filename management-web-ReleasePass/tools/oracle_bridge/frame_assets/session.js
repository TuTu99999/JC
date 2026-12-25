'use strict';
(() => {
  const op = new URLSearchParams(location.search).get('op');
  const parents = ['http://127.0.0.1:5173', 'http://localhost:5173'];
  let token, origin, pending = false, stopped = false;
  function emit(kind, extra = {}) {
    const data = {type:'releasepass.card-session',version:1,flow:'session',operation_id:op,kind,...extra};
    if(origin) parent.postMessage(data,origin);
    else for(const target of parents) parent.postMessage(data,target);
  }
  async function refresh() {
    if(!token || pending || stopped || document.hidden) return;
    pending = true;
    try {
      const response = await fetch('/card-console/connection/status',{headers:{Authorization:'Bearer '+token},credentials:'omit',redirect:'error',cache:'no-store',signal:AbortSignal.timeout(4000)});
      if(response.ok) emit('snapshot',await response.json());
      else {
        emit('snapshot',{connected:false});
        if(response.status === 401 || response.status === 403) void release().catch(()=>{});
      }
    } catch { emit('offline'); }
    finally { pending = false; }
  }
  async function disconnect() {
    if(!token || stopped) return;
    try {
      const response = await fetch('/card-console/release',{method:'POST',headers:{Authorization:'Bearer '+token},credentials:'omit',redirect:'error'});
      if(response.ok) emit('snapshot',{connected:false});
      else emit('offline');
    } catch { emit('offline'); }
  }
  async function release() {
    if(stopped) { emit('released'); return; }
    stopped = true;
    clearInterval(timer);
    const authorization = token;
    token = undefined;
    try {
      if(authorization) await fetch('/card-console/release',{method:'POST',headers:{Authorization:'Bearer '+authorization},credentials:'omit',keepalive:true});
    } finally { emit('released'); }
  }
  window.addEventListener('message',event => {
    if(event.source !== parent || !parents.includes(event.origin)) return;
    const data = event.data;
    if(!data || data.version !== 1 || data.flow !== 'session' || data.operation_id !== op) return;
    if(data.type === 'releasepass.bridge.authorize' && typeof data.token === 'string' && !token && !stopped) {
      token = data.token; origin = event.origin; void refresh();
    } else if(event.origin === origin && data.type === 'releasepass.card-session.refresh') void refresh();
    else if(event.origin === origin && data.type === 'releasepass.card-session.disconnect') void disconnect();
    else if(event.origin === origin && data.type === 'releasepass.card-session.release') void release().catch(()=>{});
  });
  const timer = setInterval(refresh,10000);
  document.addEventListener('visibilitychange',() => { if(!document.hidden) void refresh(); });
  window.addEventListener('pagehide',() => {
    // Reload and tab close look the same here: ask the bridge to release later.
    // A reloaded page reads status within seconds and cancels; a closed tab frees the card.
    if(token && !stopped) void fetch('/card-console/release-soon',{method:'POST',headers:{Authorization:'Bearer '+token},credentials:'omit',keepalive:true}).catch(()=>{});
    stopped = true; token = undefined; clearInterval(timer);
  });
  emit('ready');
})();
