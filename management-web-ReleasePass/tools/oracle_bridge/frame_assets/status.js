'use strict';
(() => {
  const op = new URLSearchParams(location.search).get('op');
  const parents = ['http://127.0.0.1:5173', 'http://localhost:5173'];
  let token, origin, pending = false, stopped = false;
  function emit(kind, extra = {}) {
    const data = {type: 'releasepass.card-service', version: 1, flow: 'status', operation_id: op, kind, ...extra};
    if (origin) parent.postMessage(data, origin);
    else for (const allowed of parents) parent.postMessage(data, allowed);
  }
  async function measure() {
    if (!token || pending || stopped || document.visibilityState === 'hidden') return;
    pending = true;
    try {
      const response = await fetch('/card-console/status', {headers: {Authorization: 'Bearer ' + token},
        signal: AbortSignal.timeout(4000), credentials: 'omit', redirect: 'error', cache: 'no-store'});
      if (!response.ok) {
        emit('snapshot', {bridge: 'online', reader: 'unknown', error_code: 'STATUS_UNAVAILABLE'});
        if (response.status === 401 || response.status === 403) stopped = true;
        return;
      }
      emit('snapshot', await response.json());
    } catch { emit('snapshot', {bridge: 'offline', reader: 'unknown'}); }
    finally { pending = false; }
  }
  window.addEventListener('message', event => {
    if (event.source !== parent || !parents.includes(event.origin)) return;
    const data = event.data;
    if (!data || data.version !== 1 || data.flow !== 'status' || data.operation_id !== op) return;
    if (data.type === 'releasepass.bridge.authorize' && typeof data.token === 'string' && !token) {
      token = data.token; origin = event.origin; void measure();
    } else if (data.type === 'releasepass.card-service.refresh' && event.origin === origin) void measure();
  });
  document.addEventListener('visibilitychange', () => { if (!document.hidden) void measure(); });
  const timer = setInterval(measure, 10000);
  window.addEventListener('pagehide', () => { stopped = true; token = undefined; clearInterval(timer); });
  // Unlike operation frames, this observer must NEVER release another frame's reader.
  emit('ready');
})();
