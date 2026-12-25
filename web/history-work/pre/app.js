/* AirBot by Whitelion - custom chat frontend. Talks to Dify through /api-proxy (API key stays on the server). */
(function () {
  'use strict';
  var API = '/api-proxy';
  var STORE_USER = 'wl_airbot_user_id';
  var STORE_LEAD = 'wl_airbot_lead';
  var SECURE_URL = 'https://airbot.whitelion.in';
  var STARTERS = [
    'What is AirQube and what does "More with Less" mean?',
    'How is Z08 different from Z10?',
    'How can I unlock the AirLock smart lock?',
    'Does AirQube work without internet or Wi-Fi?',
    'Do I need the G1 Pro gateway for Apple HomeKit?',
    'What is the warranty on AirQube products?'
  ];

  var $ = function (id) { return document.getElementById(id); };
  var state = { userId: null, lead: null, conversationId: null, busy: false, sttEnabled: true };

  function storage(kind) { try { return window[kind]; } catch (e) { return null; } }
  function uuid() {
    if (window.crypto && crypto.randomUUID) return crypto.randomUUID();
    return 'u-' + Date.now().toString(36) + '-' + Math.random().toString(36).slice(2, 10);
  }
  function getUserId() {
    var ls = storage('localStorage');
    var id = ls && ls.getItem(STORE_USER);
    if (!id) { id = 'web-' + uuid(); if (ls) ls.setItem(STORE_USER, id); }
    return id;
  }

  /* ---------- Markdown (safe, small subset) ---------- */
  function esc(s) { return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;'); }
  function inline(s) {
    s = esc(s);
    s = s.replace(/`([^`]+)`/g, '<code>$1</code>');
    s = s.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
    s = s.replace(/__([^_]+)__/g, '<strong>$1</strong>');
    s = s.replace(/(^|[^*])\*([^*\n]+)\*(?!\*)/g, '$1<em>$2</em>');
    s = s.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>');
    s = s.replace(/(^|[\s(])(https?:\/\/[^\s<)]+)/g, '$1<a href="$2" target="_blank" rel="noopener noreferrer">$2</a>');
    return s;
  }
  function renderMarkdown(src) {
    var lines = String(src || '').replace(/\r/g, '').split('\n');
    var html = '', para = [], list = null;
    function flushPara() { if (para.length) { html += '<p>' + para.map(inline).join('<br>') + '</p>'; para = []; } }
    function closeList() { if (list) { html += '</' + list + '>'; list = null; } }
    lines.forEach(function (line) {
      var m;
      if (!line.trim()) { flushPara(); closeList(); return; }
      if ((m = line.match(/^\s{0,3}(#{1,6})\s+(.*)$/))) { flushPara(); closeList(); html += '<h3>' + inline(m[2]) + '</h3>'; return; }
      if ((m = line.match(/^\s*(\d+)[.)]\s+(.*)$/))) {
        flushPara();
        if (list !== 'ol') { closeList(); html += '<ol' + (m[1] !== '1' ? ' start="' + parseInt(m[1], 10) + '"' : '') + '>'; list = 'ol'; }
        html += '<li>' + inline(m[2]) + '</li>'; return;
      }
      if ((m = line.match(/^\s*[-*+]\s+(.*)$/))) {
        flushPara();
        if (list !== 'ul') { closeList(); html += '<ul>'; list = 'ul'; }
        html += '<li>' + inline(m[1]) + '</li>'; return;
      }
      if (list && /^\s{2,}\S/.test(line)) { html = html.replace(/<\/li>$/, '<br>' + inline(line.trim()) + '</li>'); return; }
      closeList();
      para.push(line);
    });
    flushPara(); closeList();
    return html;
  }

  /* ---------- UI helpers ---------- */
  var messages = $('messages');
  function scrollDown() { var m = $('main'); m.scrollTop = m.scrollHeight; }
  function initials(name) {
    var parts = String(name || '').trim().split(/\s+/).filter(function (p) { return /[\p{L}\p{N}]/u.test(p); });
    if (!parts.length) return '?';
    var pick = function (w) { return Array.from(w).find(function (c) { return /[\p{L}\p{N}]/u.test(c); }) || ''; };
    var a = pick(parts[0]), b = parts.length > 1 ? pick(parts[parts.length - 1]) : '';
    return (a + b).toLocaleUpperCase();
  }
  function addMessage(role, text) {
    var row = document.createElement('div');
    row.className = 'row ' + role;
    var av = document.createElement('div');
    av.className = 'avatar ' + role;
    if (role === 'bot') { var img = document.createElement('img'); img.src = '/logo.png'; img.alt = 'Whitelion'; av.appendChild(img); }
    else { av.textContent = initials(state.lead && state.lead.name); av.setAttribute('aria-label', 'You'); }
    var bub = document.createElement('div');
    bub.className = 'bubble ' + role;
    if (role === 'bot') bub.innerHTML = renderMarkdown(text); else bub.textContent = text;
    if (role === 'bot') { row.appendChild(av); row.appendChild(bub); } else { row.appendChild(bub); row.appendChild(av); }
    messages.appendChild(row);
    scrollDown();
    return bub;
  }
  function addWelcome() {
    var first = state.lead && state.lead.name ? state.lead.name.trim().split(/\s+/)[0] : '';
    var bub = addMessage('bot', '');
    var p1 = document.createElement('p');
    p1.textContent = (first ? 'Hi ' + first + '! ' : 'Hi! ') + "I'm AirBot by Whitelion.";
    var p2 = document.createElement('p');
    p2.textContent = 'Ask me about AirQube panels, control panels, gateways, locks, sensors, installation, the AirHome Pro app or warranty.';
    bub.appendChild(p1); bub.appendChild(p2);
    var chips = document.createElement('div');
    chips.className = 'chips';
    STARTERS.forEach(function (q) {
      var b = document.createElement('button');
      b.type = 'button'; b.className = 'chip'; b.textContent = q;
      b.addEventListener('click', function () { send(q); });
      chips.appendChild(b);
    });
    bub.appendChild(chips);
    scrollDown();
  }
  var toastTimer = null;
  function toast(msg, ms) {
    var t = $('toast'); t.textContent = msg; t.hidden = false;
    clearTimeout(toastTimer); toastTimer = setTimeout(function () { t.hidden = true; }, ms || 4500);
  }
  function voiceStatus(text, cls) {
    var v = $('voiceStatus');
    if (!text) { v.hidden = true; v.textContent = ''; v.className = 'voice-status'; return; }
    v.hidden = false; v.textContent = text; v.className = 'voice-status' + (cls ? ' ' + cls : '');
  }

  /* ---------- Lead form ---------- */
  function normalizePhone(v) {
    var s = String(v || '').trim().replace(/[\s()-]/g, '');
    if (s.indexOf('+91') === 0) s = s.slice(3);
    else if (s.indexOf('0091') === 0) s = s.slice(4);
    else if (/^91\d{10}$/.test(s)) s = s.slice(2);
    else if (/^0\d{10}$/.test(s)) s = s.slice(1);
    return s;
  }
  function validPhone(v) { return /^[6-9]\d{9}$/.test(normalizePhone(v)); }

  function showChat() {
    $('startView').hidden = true;
    $('chatView').hidden = false;
    $('composer').hidden = false;
  }
  function showStart() {
    $('chatView').hidden = true;
    $('composer').hidden = true;
    $('startView').hidden = false;
  }

  $('startForm').addEventListener('submit', function (e) {
    e.preventDefault();
    var name = $('nameInput').value.trim();
    var phoneRaw = $('phoneInput').value.trim();
    var ok = true;
    if (!name) { $('nameErr').hidden = false; $('nameInput').setAttribute('aria-invalid', 'true'); ok = false; }
    else { $('nameErr').hidden = true; $('nameInput').removeAttribute('aria-invalid'); }
    if (!validPhone(phoneRaw)) { $('phoneErr').hidden = false; $('phoneInput').setAttribute('aria-invalid', 'true'); ok = false; }
    else { $('phoneErr').hidden = true; $('phoneInput').removeAttribute('aria-invalid'); }
    if (!ok) return;
    state.lead = { name: name.slice(0, 48), phone: normalizePhone(phoneRaw) };
    var ss = storage('sessionStorage'); if (ss) ss.setItem(STORE_LEAD, JSON.stringify(state.lead));
    state.conversationId = null;
    messages.innerHTML = '';
    showChat();
    addWelcome();
    $('textInput').focus();
  });

  $('newChat').addEventListener('click', function () {
    stopRecording(true);
    state.conversationId = null;
    messages.innerHTML = '';
    if (state.lead) { showChat(); addWelcome(); }
    else { showStart(); }
  });

  /* ---------- Chat streaming ---------- */
  function setBusy(b) {
    state.busy = b;
    $('sendBtn').disabled = b;
  }
  function friendlyError(status) {
    if (status === 429) return 'Many visitors are asking questions right now. Please try again in a few seconds.';
    return 'Sorry, I could not get an answer right now. Please try again, or ask the Whitelion team at the booth.';
  }

  async function send(text) {
    text = String(text || '').trim();
    if (!text || state.busy || !state.lead) return;
    addMessage('user', text);
    $('textInput').value = ''; autoGrow();
    setBusy(true);
    var bub = addMessage('bot', '');
    bub.innerHTML = '<span class="typing" aria-label="Typing"><i></i><i></i><i></i></span>';
    var answer = '';
    try {
      var body = {
        inputs: { name: state.lead.name, phone: state.lead.phone },
        query: text,
        response_mode: 'streaming',
        user: state.userId,
        conversation_id: state.conversationId || ''
      };
      var res = await fetch(API + '/chat-messages', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
      if (!res.ok || !res.body) {
        var errText = ''; try { var j = await res.json(); errText = j.message || ''; } catch (e) {}
        bub.innerHTML = renderMarkdown(/rate limit|429/i.test(errText) ? friendlyError(429) : friendlyError(res.status));
        setBusy(false); return;
      }
      var reader = res.body.getReader();
      var dec = new TextDecoder();
      var buf = '';
      var failed = false;
      while (true) {
        var chunk = await reader.read();
        if (chunk.done) break;
        buf += dec.decode(chunk.value, { stream: true });
        var parts = buf.split('\n');
        buf = parts.pop();
        for (var i = 0; i < parts.length; i++) {
          var line = parts[i].trim();
          if (line.indexOf('data:') !== 0) continue;
          var ev; try { ev = JSON.parse(line.slice(5).trim()); } catch (e) { continue; }
          if (ev.conversation_id && !state.conversationId) state.conversationId = ev.conversation_id;
          if (ev.event === 'message' || ev.event === 'agent_message') {
            answer += ev.answer || '';
            bub.innerHTML = renderMarkdown(answer);
            scrollDown();
          } else if (ev.event === 'message_replace') {
            answer = ev.answer || '';
            bub.innerHTML = renderMarkdown(answer);
          } else if (ev.event === 'error') {
            failed = true;
            bub.innerHTML = renderMarkdown(/rate limit|429/i.test(ev.message || '') ? friendlyError(429) : friendlyError(500));
          }
        }
      }
      if (!answer && !failed) bub.innerHTML = renderMarkdown(friendlyError(500));
    } catch (e) {
      bub.innerHTML = renderMarkdown(friendlyError(0));
    }
    setBusy(false);
    scrollDown();
  }

  $('sendBtn').addEventListener('click', function () { send($('textInput').value); });
  function autoGrow() { var t = $('textInput'); t.style.height = 'auto'; t.style.height = Math.min(t.scrollHeight, 140) + 'px'; }
  $('textInput').addEventListener('input', autoGrow);
  $('textInput').addEventListener('keydown', function (e) {
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); send($('textInput').value); }
  });

  /* ---------- Voice (mic) ---------- */
  var rec = { stream: null, ctx: null, src: null, proc: null, chunks: [], length: 0, active: false, timer: null };

  function micSupported() {
    return !!(navigator.mediaDevices && navigator.mediaDevices.getUserMedia && (window.AudioContext || window.webkitAudioContext));
  }
  function setMicState(s) {
    var m = $('micBtn');
    m.classList.toggle('recording', s === 'recording');
    m.classList.toggle('busy', s === 'busy');
    m.setAttribute('aria-label', s === 'recording' ? 'Stop recording' : 'Ask by voice');
  }

  async function startRecording() {
    if (!window.isSecureContext) {
      toast('Voice needs the secure link: ' + SECURE_URL, 7000);
      return;
    }
    if (!micSupported()) { toast('Voice input is not supported in this browser. Please type your question.'); return; }
    try {
      rec.stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true } });
    } catch (e) {
      toast('Microphone access was blocked. Please allow the microphone or type your question.', 6000);
      return;
    }
    var AC = window.AudioContext || window.webkitAudioContext;
    rec.ctx = new AC();
    rec.src = rec.ctx.createMediaStreamSource(rec.stream);
    rec.proc = rec.ctx.createScriptProcessor(4096, 1, 1);
    rec.chunks = []; rec.length = 0;
    rec.proc.onaudioprocess = function (ev) {
      if (!rec.active) return;
      var d = ev.inputBuffer.getChannelData(0);
      rec.chunks.push(new Float32Array(d));
      rec.length += d.length;
    };
    var mute = rec.ctx.createGain(); mute.gain.value = 0;
    rec.src.connect(rec.proc); rec.proc.connect(mute); mute.connect(rec.ctx.destination);
    rec.active = true;
    setMicState('recording');
    voiceStatus('Listening… tap to stop', 'rec');
    rec.timer = setTimeout(function () { stopRecording(false); }, 30000);
  }

  function encodeWav(samples, sampleRate) {
    var buf = new ArrayBuffer(44 + samples.length * 2);
    var v = new DataView(buf);
    function ws(o, s) { for (var i = 0; i < s.length; i++) v.setUint8(o + i, s.charCodeAt(i)); }
    ws(0, 'RIFF'); v.setUint32(4, 36 + samples.length * 2, true); ws(8, 'WAVE');
    ws(12, 'fmt '); v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true);
    v.setUint32(24, sampleRate, true); v.setUint32(28, sampleRate * 2, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true);
    ws(36, 'data'); v.setUint32(40, samples.length * 2, true);
    for (var i = 0; i < samples.length; i++) { var s = Math.max(-1, Math.min(1, samples[i])); v.setInt16(44 + i * 2, s < 0 ? s * 0x8000 : s * 0x7FFF, true); }
    return new Blob([buf], { type: 'audio/wav' });
  }
  function downsample(buffer, fromRate, toRate) {
    if (toRate >= fromRate) return buffer;
    var ratio = fromRate / toRate;
    var len = Math.floor(buffer.length / ratio);
    var out = new Float32Array(len);
    for (var i = 0; i < len; i++) {
      var start = Math.floor(i * ratio), end = Math.min(buffer.length, Math.floor((i + 1) * ratio));
      var sum = 0; for (var j = start; j < end; j++) sum += buffer[j];
      out[i] = end > start ? sum / (end - start) : 0;
    }
    return out;
  }

  async function stopRecording(cancel) {
    if (!rec.active) return;
    rec.active = false;
    clearTimeout(rec.timer);
    try { rec.proc.disconnect(); rec.src.disconnect(); } catch (e) {}
    try { rec.stream.getTracks().forEach(function (t) { t.stop(); }); } catch (e) {}
    var rate = rec.ctx ? rec.ctx.sampleRate : 48000;
    try { if (rec.ctx) await rec.ctx.close(); } catch (e) {}
    setMicState('idle');
    if (cancel) { voiceStatus(''); return; }
    var all = new Float32Array(rec.length), off = 0;
    rec.chunks.forEach(function (c) { all.set(c, off); off += c.length; });
    if (all.length < rate * 0.4) { voiceStatus(''); toast('That was too short. Tap the mic and speak your question.'); return; }
    var wav = encodeWav(downsample(all, rate, 16000), 16000);
    setMicState('busy');
    voiceStatus('Converting your voice to text…');
    try {
      var fd = new FormData();
      fd.append('file', wav, 'voice.wav');
      fd.append('user', state.userId);
      var res = await fetch(API + '/audio-to-text', { method: 'POST', body: fd });
      var data = await res.json().catch(function () { return {}; });
      if (!res.ok) throw new Error(data.message || ('HTTP ' + res.status));
      var text = String(data.text || '').trim();
      if (!text) { toast('Sorry, I could not hear that clearly. Please try again or type your question.'); }
      else { $('textInput').value = text; autoGrow(); send(text); }
    } catch (e) {
      toast('Voice input failed. Please type your question.');
    }
    setMicState('idle');
    voiceStatus('');
  }

  $('micBtn').addEventListener('click', function () {
    if (state.busy || $('micBtn').classList.contains('busy')) return;
    if (rec.active) stopRecording(false); else startRecording();
  });

  /* ---------- Init ---------- */
  state.userId = getUserId();
  var ss = storage('sessionStorage');
  try { var saved = ss && ss.getItem(STORE_LEAD); if (saved) state.lead = JSON.parse(saved); } catch (e) {}
  if (state.lead && state.lead.name && state.lead.phone) { showChat(); addWelcome(); }
  else { showStart(); }
  fetch(API + '/parameters?user=' + encodeURIComponent(state.userId)).then(function (r) { return r.json(); }).then(function (p) {
    if (p && p.speech_to_text && p.speech_to_text.enabled === false) { state.sttEnabled = false; $('micBtn').hidden = true; }
  }).catch(function () {});
})();
