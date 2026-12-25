/* Whitelion: visitor initials avatar + basic mobile number check for the AirQube chat */
(function () {
  'use strict';
  var NAME_KEY = 'wl_airqube_visitor_name';
  var typedName = '';

  function initials(name) {
    try {
      var parts = String(name || '').trim().split(/\s+/).filter(function (p) { return /[\p{L}\p{N}]/u.test(p); });
      if (!parts.length) return '';
      var first = Array.from(parts[0]).find(function (c) { return /[\p{L}\p{N}]/u.test(c); }) || '';
      var last = '';
      if (parts.length > 1) last = Array.from(parts[parts.length - 1]).find(function (c) { return /[\p{L}\p{N}]/u.test(c); }) || '';
      return (first + last).toLocaleUpperCase();
    } catch (e) { return ''; }
  }

  function nameInput() { return document.querySelector('input[placeholder="Your name"]'); }
  function phoneInput() { return document.querySelector('input[placeholder="Mobile number"]'); }

  function currentName() {
    var el = nameInput();
    if (el && el.value && el.value.trim()) return el.value.trim();
    if (typedName) return typedName;
    try { return localStorage.getItem(NAME_KEY) || ''; } catch (e) { return ''; }
  }

  function rememberName() {
    var el = nameInput();
    if (el && el.value && el.value.trim()) {
      typedName = el.value.trim();
      try { localStorage.setItem(NAME_KEY, typedName); } catch (e) {}
    }
  }

  function phoneLooksValid(v) {
    var digits = String(v || '').replace(/[^0-9]/g, '');
    return digits.length >= 10 && digits.length <= 15 && /^[+0-9 ()-]+$/.test(String(v || '').trim());
  }

  function showPhoneError(show) {
    var ph = phoneInput();
    if (!ph) return;
    var box = ph.parentElement;
    var msg = box && box.querySelector('.wl-phone-error');
    if (show) {
      ph.setAttribute('data-invalid', '');
      ph.style.borderColor = '#B42318';
      if (box && !msg) {
        msg = document.createElement('div');
        msg.className = 'wl-phone-error';
        msg.textContent = 'Please enter a valid mobile number (10 to 15 digits).';
        msg.style.cssText = 'color:#B42318;font-size:12px;margin-top:4px;';
        box.appendChild(msg);
      }
    } else {
      ph.removeAttribute('data-invalid');
      ph.style.borderColor = '';
      if (msg) msg.remove();
    }
  }

  document.addEventListener('input', function (e) {
    try {
      var t = e.target;
      if (t && t.matches && t.matches('input[placeholder="Your name"]')) rememberName();
      if (t && t.matches && t.matches('input[placeholder="Mobile number"]')) showPhoneError(false);
    } catch (err) {}
  }, true);

  document.addEventListener('click', function (e) {
    try {
      var btn = e.target && e.target.closest ? e.target.closest('button') : null;
      if (!btn || (btn.textContent || '').trim() !== 'Start Chat') return;
      rememberName();
      var ph = phoneInput();
      if (ph && !phoneLooksValid(ph.value)) {
        e.preventDefault();
        e.stopPropagation();
        if (e.stopImmediatePropagation) e.stopImmediatePropagation();
        showPhoneError(true);
        ph.focus();
      }
    } catch (err) {}
  }, true);

  function renderAvatars() {
    try {
      var ini = initials(currentName());
      var icons = document.querySelectorAll('.question-default-user-icon');
      for (var i = 0; i < icons.length; i++) {
        var icon = icons[i];
        var holder = icon.parentElement;
        if (!holder) continue;
        var badge = holder.querySelector('.wl-initials-avatar');
        if (!ini) {
          if (badge) badge.remove();
          icon.style.display = '';
          continue;
        }
        if (!badge) {
          badge = document.createElement('div');
          badge.className = 'wl-initials-avatar';
          holder.style.position = holder.style.position || 'relative';
          holder.appendChild(badge);
        }
        if (badge.textContent !== ini) badge.textContent = ini;
        badge.style.fontSize = ini.length > 1 ? '14px' : '16px';
        icon.style.display = 'none';
      }
    } catch (e) {}
  }

  function start() {
    renderAvatars();
    var pending = false;
    var obs = new MutationObserver(function () {
      if (pending) return;
      pending = true;
      requestAnimationFrame(function () { pending = false; rememberName(); renderAvatars(); });
    });
    obs.observe(document.documentElement, { childList: true, subtree: true });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
})();
