'use strict';
(() => {
  // One native, labelled input keeps paste, password masking and screen readers
  // reliable. The six visual slots never receive a separate copy of the PIN.
  const nativeValue = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value');
  for (const input of document.querySelectorAll('input[type="password"][inputmode="numeric"]')) {
    if (input.closest('.pin-code')) continue;
    input.maxLength = 6;
    input.minLength = 6;
    input.pattern = '[0-9]{6}';
    input.spellcheck = false;
    input.setAttribute('autocapitalize', 'off');
    const group = document.createElement('span');
    group.className = 'pin-code';
    const visual = document.createElement('span');
    visual.className = 'pin-code__slots';
    visual.setAttribute('aria-hidden', 'true');
    const slots = Array.from({ length: 6 }, () => {
      const slot = document.createElement('span');
      slot.className = 'pin-code__slot';
      visual.append(slot);
      return slot;
    });
    input.before(group);
    group.append(input, visual);
    function draw() {
      const value = nativeValue.get.call(input);
      const focused = document.activeElement === input;
      const current = Math.min(input.selectionStart ?? value.length, 5);
      group.classList.toggle('is-invalid', input.getAttribute('aria-invalid') === 'true');
      slots.forEach((slot, index) => {
        slot.textContent = value[index] ? input.type === 'password' ? '●' : value[index] : '';
        slot.classList.toggle('is-filled', index < value.length);
        slot.classList.toggle('is-current', focused && index === current);
      });
    }
    function sanitize(value) { return String(value).replace(/[^0-9]/g, '').slice(0, 6); }
    // Existing operations clear .value directly, including on error/pagehide.
    // Update the visual slots synchronously so no old masked digits remain.
    Object.defineProperty(input, 'value', {
      configurable: true,
      get() { return nativeValue.get.call(this); },
      set(value) { nativeValue.set.call(this, sanitize(value)); draw(); },
    });
    input.addEventListener('input', () => {
      const clean = sanitize(input.value);
      if (clean !== input.value) input.value = clean;
      group.classList.remove('is-invalid');
      draw();
    });
    input.addEventListener('beforeinput', event => {
      if (event.inputType === 'insertText' && event.data && /[^0-9]/.test(event.data)) event.preventDefault();
    });
    input.addEventListener('paste', event => {
      if (!event.clipboardData) return;
      event.preventDefault();
      const start = input.selectionStart ?? input.value.length;
      const end = input.selectionEnd ?? start;
      const pasted = sanitize(event.clipboardData.getData('text'));
      input.value = input.value.slice(0, start) + pasted + input.value.slice(end);
      const cursor = Math.min(start + pasted.length, 6);
      input.setSelectionRange(cursor, cursor);
      input.dispatchEvent(new Event('input', { bubbles: true }));
    });
    input.addEventListener('pointerdown', event => {
      if (input.disabled || input.readOnly) return;
      const boxes = slots.map(slot => slot.getBoundingClientRect());
      let index = boxes.findIndex(box => event.clientX < box.right);
      if (index < 0) index = 5;
      const cursor = Math.min(index, input.value.length);
      requestAnimationFrame(() => { input.setSelectionRange(cursor, cursor); draw(); });
    });
    for (const event of ['focus', 'blur', 'keyup', 'click', 'select']) input.addEventListener(event, draw);
    input.addEventListener('invalid', () => group.classList.add('is-invalid'));
    new MutationObserver(draw).observe(input, { attributes: true, attributeFilter: ['type', 'disabled', 'aria-invalid'] });
    input.form?.addEventListener('reset', () => queueMicrotask(draw));
    window.addEventListener('pagehide', () => { input.value = ''; });
    input.value = input.value;
  }
})();
