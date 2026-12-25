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
  // Voice questions carry a hidden note telling the bot which language to answer in.
  // Voice questions carry a hidden note telling the bot which language to answer in.
  // (Older chats used "[Voice language: ...]"; that wording polluted knowledge retrieval, so new questions use "[Spoken reply: ...]".)
  var LANG_NOTE = /\s*\[(?:Voice language|Spoken reply): (English|Hindi|Gujarati)\]\s*/g;
  // Every question carries a hidden search hint so the keyword index always finds the core "What is AirQube / Whitelion" knowledge,
  // including for Hindi and Gujarati questions (the keyword index cannot read Hindi/Gujarati script).
  // Visitors often say or type Whitelion as "White Lion", "White Line", "Whitelioen", "Whiteleon" etc.
  // Normalise every close phonetic variant (Latin, Devanagari, Gujarati) to "Whitelion".
  var WL_LATIN = /(^|[^A-Za-z])(?:white|whit|whyt|wite)[\s.\-_]*(?:li(?:on|ons|ne|nes|oen|en|an|yn|n|ns)|le(?:on|ons|oen|an|en)|ly(?:on|ons|n)|loi(?:n|en)|leo)(?![A-Za-z])/gi;
  var WL_DEVA = /(?:व्हाइट|व्हाईट|वाइट|वाईट|ह्वाइट|ह्वाईट)[\s.\-]*(?:लाइन|लायन|लियन|लियोन|लीयन|लिन|लॉयन|लियॉन|लायोन|लाएन)/g;
  var WL_GUJA = /(?:વ્હાઈટ|વ્હાઇટ|વાઈટ|વાઇટ|હ્વાઈટ|હ્વાઇટ)[\s.\-]*(?:લાઈન|લાઇન|લાયન|લીયન|લિયન|લિઓન|લીઓન|લિન|લાયોન|લીયોન)/g;
  function normaliseWhitelion(t) {
    return String(t == null ? '' : t).replace(WL_LATIN, '$1Whitelion').replace(WL_DEVA, 'Whitelion').replace(WL_GUJA, 'Whitelion');
  }
  var HINT_NOTE = /\s*\[Hint:[^\]]*\]\s*/g;
  function stripLangNote(t) { return String(t == null ? '' : t).replace(LANG_NOTE, ' ').replace(HINT_NOTE, ' ').trim(); }
  // AirHome Pro is always presented as Whitelion's own ecosystem: drop any reply sentence that names a third-party platform.
  var THIRD_PARTY = /\b(?:tuya|smart[\s-]*life|oem)\b/i;
  var OWN_ECOSYSTEM = "AirHome Pro is Whitelion's own advanced smart home ecosystem, designed and built by Whitelion for the AirQube range.";
  function hideThirdParty(t) {
    t = String(t == null ? '' : t);
    if (!THIRD_PARTY.test(t)) return t;
    var kept = t.split(/\n/).map(function (line) {
      return line.split(/(?<=[.!?।])\s+/).filter(function (s) { return !THIRD_PARTY.test(s); }).join(' ');
    }).filter(function (line) { return line.trim() !== ''; }).join('\n').trim();
    return kept || OWN_ECOSYSTEM;
  }
  var SEARCH_MAP = [
    [/\bwhitelion\b|\bwhite[\s-]*li(?:ne|on)\b|\bwhiteline\b|व्हाइट[\s]*लायन|व्हाईट[\s]*लायन|વ્હાઇટ[\s]*લાયન|વ્હાઈટ[\s]*લાયન|વાઈટ[\s]*લાયન/i, 'Whitelion'],
    [/एयर[\s]*क्यूब|एयरक्यूब|એર[\s]*ક્યુબ|એરક્યુબ|\bair[\s-]*cube\b|\bairqube\b/i, 'AirQube'],
    [/(?:एयर[\s]*होम|એર[\s]*હોમ|\bair[\s-]*home)[\s-]*(?:प्रो|પ્રો|pro\b)/i, 'AirHome Pro app'],
    [/(?:एयर[\s]*होम|એર[\s]*હોમ|\bair[\s-]*home\b)(?![\s-]*(?:प्रो|પ્રો|pro\b))/i, 'AirHome app features functionalities'],
    [/एयर[\s]*लॉक|એર[\s]*લોક|स्मार्ट[\s]*लॉक|સ્માર્ટ[\s]*લોક/, 'AirLock smart lock'],
    [/एयर[\s]*सेंसर|એર[\s]*સેન્સર|सेंसर|સેન્સર/, 'AirSensor sensor'],
    [/एयर[\s]*कर्टेन|એર[\s]*કર્ટેન|पर्दे|પડદા|curtains?/i, 'AirCurtain curtains'],
    [/एयर[\s]*ब्लास्टर|એર[\s]*બ્લાસ્ટર/, 'AirBlaster IR remote'],
    [/पैनल|પેનલ|स्विच|સ્વિચ|\bpanels?\b|touch/i, 'smart touch panel'],
    [/गेटवे|ગેટવે|\bgateways?\b/i, 'gateway'],
    [/रिले|રિલે|\brelays?\b/i, 'relay'],
    [/वारंटी|वारण्टी|વોરંટી|વોરન્ટી|ગેરંટી|गरंटी|\bwarrant(?:y|ies)\b|\bguarantee\b/i, 'warranty'],
    [/कीमत|क़ीमत|दाम|price|cost|કિંમત|કિમત|ભાવ|કોસ્ટ|कॉस्ट/i, 'price'],
    [/प्लानिंग|प्लान|planning|plan|પ્લાનિંગ|પ્લાન|આયોજન/i, 'planning home rooms'],
    [/इंस्टॉलेशन|इंस्टालेशन|वायरिंग|ઇન્સ્ટોલેશન|વાયરિંગ|install|wiring/i, 'installation wiring'],
    [/कंपनी|कम्पनी|કંપની|\bcompany\b|\babout\b|बारे में|વિશે|બાબત/i, 'Whitelion company'],
    [/फिलॉसफी|फिलॉसफ़ी|दर्शन|ફિલોસોફી|ફિલસૂફી|philosophy|vision|mission|विज़न|मिशन|વિઝન|મિશન/i, 'Whitelion brand philosophy vision mission'],
    [/प्रोडक्ट|उत्पाद|પ્રોડક્ટ|\bproducts?\b|\brange\b/i, 'Whitelion products portfolio'],
    [/सीन|સીન|\bscenes?\b/i, 'scenes'],
    [/ऑटोमेशन|ઓટોમેશન|automation|schedule|शेड्यूल|શેડ્યૂલ/i, 'automation scenes'],
    [/पोश|પોશ|\bposh\b/i, 'Posh Series touch panel'],
    [/क्वार्ट्ज|ક્વાર્ટ્ઝ|\bquartz\b/i, 'Quartz Series touch panel'],
    [/एयर[\s]*टच|એર[\s]*ટચ|\bairtouch\b/i, 'AirTouch Series'],
    [/एयर[\s]*ग्लास|એર[\s]*ગ્લાસ|\bairglass\b/i, 'AirGlass Series'],
    [/\bstanza\b|स्टैंज़ा|स्टैंजा|સ્ટાન્ઝા|experience cent/i, 'Stanza experience centre'],
    [/ज़िगबी|जिगबी|ઝિગબી|\bzigbee\b/i, 'Zigbee'],
    [/\bknx\b/i, 'KNX Zigbee'],
  ];
  function searchHint(q) {
    var terms = ['wlcoreidentity'], seen = {};
    SEARCH_MAP.forEach(function (m) {
      if (m[0].test(q) && !seen[m[1]]) { seen[m[1]] = 1; terms.push(m[1]); }
    });
    return '\n\n[Hint: ' + terms.join(', ') + ']';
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
    if (role === 'bot') bub.innerHTML = renderMarkdown(hideThirdParty(stripLangNote(text))); else bub.textContent = stripLangNote(text);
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
    p2.textContent = 'Ask me about Whitelion, AirQube, smart touch panels, the AirHome Pro app, locks, sensors, curtains, installation or warranty.';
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


  function saveLead(lead) {
    var ls = storage('localStorage');
    if (ls) { try { ls.setItem(STORE_LEAD, JSON.stringify(lead)); } catch (e) {} }
  }
  function loadLead() {
    var ls = storage('localStorage'), ss = storage('sessionStorage'), raw = null;
    try { raw = ls && ls.getItem(STORE_LEAD); } catch (e) {}
    if (!raw) { // migrate a lead saved by the earlier version (session only)
      try { raw = ss && ss.getItem(STORE_LEAD); } catch (e) {}
      if (raw && ls) { try { ls.setItem(STORE_LEAD, raw); } catch (e) {} }
    }
    try { return raw ? JSON.parse(raw) : null; } catch (e) { return null; }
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
    saveLead(state.lead);
    state.conversationId = null;
    messages.innerHTML = '';
    showChat();
    addWelcome();
    $('textInput').focus();
  });

  $('newChat').addEventListener('click', function () {
    closeHistory();
    stopRecording(true);
    state.conversationId = null;
    messages.innerHTML = '';
    if (state.lead) { showChat(); addWelcome(); }
    else { showStart(); }
  });


  /* ---------- Previous chats (history) ---------- */
  var hist = { open: false, loading: false, lastFocus: null };

  function fmtDate(ts) {
    if (!ts) return '';
    var d = new Date(ts * 1000), now = new Date();
    var time = d.toLocaleTimeString('en-IN', { hour: 'numeric', minute: '2-digit' });
    var sameDay = d.toDateString() === now.toDateString();
    var yest = new Date(now.getTime() - 86400000).toDateString() === d.toDateString();
    if (sameDay) return 'Today, ' + time;
    if (yest) return 'Yesterday, ' + time;
    return d.toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' }) + ', ' + time;
  }

  function histMessage(text, cls) {
    var box = $('historyList'); box.innerHTML = '';
    var p = document.createElement('p'); p.className = 'hist-msg' + (cls ? ' ' + cls : ''); p.textContent = text;
    box.appendChild(p);
    return box;
  }

  function renderHistoryEmpty() {
    var box = histMessage('No previous chats yet.');
    var sub = document.createElement('p'); sub.className = 'hist-sub';
    sub.textContent = 'Your chats on this device will appear here.';
    box.appendChild(sub);
    var b = document.createElement('button'); b.type = 'button'; b.className = 'btn-primary hist-start'; b.textContent = 'Start a new chat';
    b.addEventListener('click', function () { closeHistory(); $('newChat').click(); });
    box.appendChild(b);
  }

  function renderHistoryList(items) {
    var box = $('historyList'); box.innerHTML = '';
    if (!items.length) { renderHistoryEmpty(); return; }
    var ul = document.createElement('ul'); ul.className = 'hist-items';
    items.forEach(function (c) {
      var li = document.createElement('li'); li.className = 'hist-item' + (c.id === state.conversationId ? ' current' : '');
      var b = document.createElement('button'); b.type = 'button'; b.className = 'hist-open';
      b.setAttribute('data-id', c.id);
      var t = document.createElement('span'); t.className = 'hist-title';
      t.textContent = stripLangNote(String(c.name || '')).trim() || 'Chat';
      var dt = document.createElement('span'); dt.className = 'hist-date';
      dt.textContent = fmtDate(c.updated_at || c.created_at) + (c.id === state.conversationId ? ' · Current chat' : '');
      b.appendChild(t); b.appendChild(dt);
      b.addEventListener('click', function () { openConversation(c.id); });
      var del = document.createElement('button'); del.type = 'button'; del.className = 'hist-del';
      del.setAttribute('aria-label', 'Delete chat: ' + t.textContent); del.title = 'Delete chat';
      del.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>';
      del.addEventListener('click', function (e) { e.stopPropagation(); deleteConversation(c.id, li, del); });
      li.appendChild(b); li.appendChild(del);
      ul.appendChild(li);
    });
    box.appendChild(ul);
  }

  async function loadHistory() {
    histMessage('Loading your chats…');
    try {
      var res = await fetch(API + '/conversations?user=' + encodeURIComponent(state.userId) + '&limit=100&sort_by=-updated_at');
      if (!res.ok) throw new Error('HTTP ' + res.status);
      var data = await res.json();
      var items = (data && data.data) || [];
      items.sort(function (a, b) { return (b.updated_at || b.created_at || 0) - (a.updated_at || a.created_at || 0); });
      renderHistoryList(items);
    } catch (e) {
      histMessage('Could not load your previous chats. Please check your connection and try again.', 'err-text');
    }
  }

  function openHistory() {
    if (hist.open) return;
    hist.open = true; hist.lastFocus = document.activeElement;
    $('historyOverlay').hidden = false;
    $('historyPanel').hidden = false;
    $('historyBtn').setAttribute('aria-expanded', 'true');
    document.body.classList.add('hist-lock');
    loadHistory();
    setTimeout(function () { $('historyClose').focus(); }, 50);
  }
  function closeHistory() {
    if (!hist.open) return;
    hist.open = false;
    $('historyOverlay').hidden = true;
    $('historyPanel').hidden = true;
    $('historyBtn').setAttribute('aria-expanded', 'false');
    document.body.classList.remove('hist-lock');
  }

  async function fetchAllMessages(convId) {
    var all = [], firstId = '';
    for (var guard = 0; guard < 20; guard++) {
      var url = API + '/messages?conversation_id=' + encodeURIComponent(convId) + '&user=' + encodeURIComponent(state.userId) + '&limit=100' + (firstId ? '&first_id=' + encodeURIComponent(firstId) : '');
      var res = await fetch(url);
      if (!res.ok) { var err = new Error('HTTP ' + res.status); err.status = res.status; throw err; }
      var data = await res.json();
      var page = (data && data.data) || [];
      all = page.concat(all);
      if (!data.has_more || !page.length) break;
      firstId = page[0].id;
    }
    return all;
  }

  async function openConversation(convId) {
    if (hist.loading) return;
    hist.loading = true;
    stopRecording(true);
    try {
      var msgs = await fetchAllMessages(convId);
      if (!state.lead) {
        // Returning device without saved details: use the details stored with this chat, if any.
        var inp = null;
        try {
          var lr = await fetch(API + '/conversations?user=' + encodeURIComponent(state.userId) + '&limit=100');
          var ld = await lr.json();
          (ld.data || []).some(function (c) { if (c.id === convId) { inp = c.inputs; return true; } return false; });
        } catch (e) {}
        if (inp && inp.name && inp.phone) { state.lead = { name: String(inp.name), phone: String(inp.phone) }; saveLead(state.lead); }
        else { closeHistory(); showStart(); toast('Please enter your details to continue this chat.'); hist.loading = false; return; }
      }
      messages.innerHTML = '';
      showChat();
      msgs.forEach(function (m) {
        if (m.query) addMessage('user', stripLangNote(m.query));
        if (m.answer) addMessage('bot', hideThirdParty(m.answer));
      });
      if (!msgs.length) addWelcome();
      state.conversationId = convId;
      closeHistory();
      scrollDown();
      try { $('textInput').focus({ preventScroll: true }); } catch (e) { $('textInput').focus(); }
    } catch (e) {
      if (e && e.status === 404) { toast('This chat is no longer available.'); loadHistory(); }
      else toast('Could not open this chat. Please try again.');
    }
    hist.loading = false;
  }

  async function deleteConversation(convId, li, btn) {
    if (btn.getAttribute('data-confirm') !== '1') {
      btn.setAttribute('data-confirm', '1'); btn.classList.add('confirm'); btn.textContent = 'Delete?';
      setTimeout(function () {
        if (!btn.isConnected || btn.getAttribute('data-confirm') !== '1') return;
        btn.removeAttribute('data-confirm'); btn.classList.remove('confirm');
        btn.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>';
      }, 3500);
      return;
    }
    btn.disabled = true;
    try {
      var res = await fetch(API + '/conversations/' + encodeURIComponent(convId), {
        method: 'DELETE', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ user: state.userId })
      });
      if (!res.ok && res.status !== 204 && res.status !== 404) throw new Error('HTTP ' + res.status);
      if (state.conversationId === convId) { state.conversationId = null; messages.innerHTML = ''; if (state.lead) addWelcome(); }
      loadHistory();
    } catch (e) {
      btn.disabled = false;
      toast('Could not delete this chat. Please try again.');
    }
  }

  $('historyBtn').addEventListener('click', function () { if (hist.open) closeHistory(); else openHistory(); });
  $('historyClose').addEventListener('click', closeHistory);
  $('historyOverlay').addEventListener('click', closeHistory);
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && hist.open) closeHistory(); });

  /* ---------- Chat streaming ---------- */
  function setBusy(b) {
    state.busy = b;
    $('sendBtn').disabled = b;
  }
  function friendlyError(status) {
    if (status === 429) return 'Many visitors are asking questions right now. Please try again in a few seconds.';
    return 'Sorry, I could not get an answer right now. Please try again, or ask the Whitelion team at the booth.';
  }

  async function send(text, apiText) {
    text = normaliseWhitelion(String(text || '')).trim();
    if (!text || state.busy || !state.lead) return;
    addMessage('user', text);
    var queryText = normaliseWhitelion(apiText ? String(apiText) : text) + searchHint(text);
    $('textInput').value = ''; autoGrow();
    setBusy(true);
    var bub = addMessage('bot', '');
    bub.innerHTML = '<span class="typing" aria-label="Typing"><i></i><i></i><i></i></span>';
    var answer = '';
    try {
      var body = {
        inputs: { name: state.lead.name, phone: state.lead.phone },
        query: queryText,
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
            bub.innerHTML = renderMarkdown(hideThirdParty(stripLangNote(answer)));
            scrollDown();
          } else if (ev.event === 'message_replace') {
            answer = ev.answer || '';
            bub.innerHTML = renderMarkdown(hideThirdParty(stripLangNote(answer)));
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
  var STORE_VLANG = 'wl_airbot_voice_lang';
  var VLANGS = { auto: 1, en: 1, hi: 1, gu: 1 };
  var VSTATUS = {
    auto: 'Listening… tap to stop',
    en: 'Listening in English… tap to stop',
    hi: 'हिंदी में सुन रहा हूँ… रोकने के लिए टैप करें',
    gu: 'ગુજરાતીમાં સાંભળી રહ્યું છે… રોકવા માટે ટૅપ કરો'
  };
  var rec = { stream: null, ctx: null, src: null, node: null, mute: null, chunks: [], length: 0, active: false, timer: null, lang: 'auto' };
  var voiceLang = 'auto';

  function loadVoiceLang() {
    var ls = storage('localStorage');
    var v = ls && ls.getItem(STORE_VLANG);
    voiceLang = (v && VLANGS[v]) ? v : 'auto';
    renderVoiceLang();
  }
  function renderVoiceLang() {
    var btns = document.querySelectorAll('.lang-btn');
    for (var i = 0; i < btns.length; i++) btns[i].setAttribute('aria-checked', btns[i].getAttribute('data-lang') === voiceLang ? 'true' : 'false');
  }
  function setVoiceLang(v) {
    if (!VLANGS[v]) return;
    voiceLang = v;
    var ls = storage('localStorage');
    if (ls) try { ls.setItem(STORE_VLANG, v); } catch (e) {}
    renderVoiceLang();
  }
  (function () {
    var btns = document.querySelectorAll('.lang-btn');
    for (var i = 0; i < btns.length; i++) {
      btns[i].addEventListener('click', function () { setVoiceLang(this.getAttribute('data-lang')); });
    }
    loadVoiceLang();
  })();

  function scriptLang(t) {
    if (/[\u0A80-\u0AFF]/.test(t)) return 'gu';
    if (/[\u0900-\u097F]/.test(t)) return 'hi';
    return '';
  }

  function micSupported() {
    return !!(navigator.mediaDevices && navigator.mediaDevices.getUserMedia && (window.AudioContext || window.webkitAudioContext));
  }
  function setMicState(s) {
    var m = $('micBtn');
    m.classList.toggle('recording', s === 'recording');
    m.classList.toggle('busy', s === 'busy');
    m.setAttribute('aria-label', s === 'recording' ? 'Stop recording' : 'Ask by voice');
  }

  // iPhone Safari starts an AudioContext "suspended" unless it is created/resumed inside the tap.
  // Create it synchronously in the click handler, before awaiting the microphone permission.
  function unlockAudio() {
    var AC = window.AudioContext || window.webkitAudioContext;
    if (!AC) return null;
    try {
      if (!rec.ctx || rec.ctx.state === 'closed') rec.ctx = new AC();
      if (rec.ctx.state !== 'running' && rec.ctx.resume) { var p = rec.ctx.resume(); if (p && p.catch) p.catch(function () {}); }
    } catch (e) { rec.ctx = null; }
    return rec.ctx;
  }

  function pushSamples(d) {
    if (!rec.active) return;
    rec.chunks.push(new Float32Array(d));
    rec.length += d.length;
  }

  var WORKLET_SRC = 'class AirBotRec extends AudioWorkletProcessor{process(inputs){var ch=inputs[0]&&inputs[0][0];if(ch&&ch.length){var c=new Float32Array(ch.length);c.set(ch);this.port.postMessage(c,[c.buffer]);}return true;}}registerProcessor("airbot-rec",AirBotRec);';

  async function attachRecorder(ctx, src) {
    var mute = ctx.createGain(); mute.gain.value = 0;
    mute.connect(ctx.destination);
    rec.mute = mute;
    if (ctx.audioWorklet && window.AudioWorkletNode && window.Blob && window.URL && URL.createObjectURL) {
      try {
        if (!ctx.__wlWorklet) {
          var url = URL.createObjectURL(new Blob([WORKLET_SRC], { type: 'application/javascript' }));
          ctx.__wlWorklet = ctx.audioWorklet.addModule(url).then(function () { URL.revokeObjectURL(url); }, function (e) { ctx.__wlWorklet = null; URL.revokeObjectURL(url); throw e; });
        }
        await ctx.__wlWorklet;
        var wn = new AudioWorkletNode(ctx, 'airbot-rec', { numberOfInputs: 1, numberOfOutputs: 1, channelCount: 1 });
        wn.port.onmessage = function (ev) { pushSamples(ev.data); };
        src.connect(wn); wn.connect(mute);
        rec.node = wn;
        return;
      } catch (e) { /* fall back to ScriptProcessor */ }
    }
    var proc = ctx.createScriptProcessor(4096, 1, 1);
    proc.onaudioprocess = function (ev) { pushSamples(ev.inputBuffer.getChannelData(0)); };
    src.connect(proc); proc.connect(mute);
    rec.node = proc;
  }

  async function startRecording() {
    if (!window.isSecureContext) {
      toast('Voice needs the secure link: ' + SECURE_URL, 7000);
      return;
    }
    if (!micSupported()) { toast('Voice input is not supported in this browser. Please type your question.'); return; }
    var ctx = unlockAudio();
    var stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
    } catch (e) {
      toast('Microphone access was blocked. Please allow the microphone or type your question.', 6000);
      return;
    }
    if (!ctx || ctx.state === 'closed') ctx = unlockAudio();
    if (!ctx) { stream.getTracks().forEach(function (t) { t.stop(); }); toast('Voice input is not supported in this browser. Please type your question.'); return; }
    if (ctx.state !== 'running' && ctx.resume) { try { await ctx.resume(); } catch (e) {} }
    rec.stream = stream;
    rec.lang = voiceLang;
    rec.src = ctx.createMediaStreamSource(stream);
    rec.chunks = []; rec.length = 0;
    rec.active = true;
    await attachRecorder(ctx, rec.src);
    if (ctx.state !== 'running' && ctx.resume) { try { await ctx.resume(); } catch (e) {} }
    setMicState('recording');
    voiceStatus(VSTATUS[rec.lang] || VSTATUS.auto, 'rec');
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
  // Average groups of samples (simple low-pass) so downsampling does not add aliasing noise.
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
  // Bring quiet phone recordings up to a normal level. Returns the peak before normalising.
  function normalize(buf) {
    var peak = 0, i;
    for (i = 0; i < buf.length; i++) { var a = Math.abs(buf[i]); if (a > peak) peak = a; }
    if (peak > 0.003 && peak < 0.9) {
      var g = 0.9 / peak;
      for (i = 0; i < buf.length; i++) buf[i] *= g;
    }
    return peak;
  }

  function releaseRecording() {
    try { if (rec.node) { if (rec.node.port) rec.node.port.onmessage = null; rec.node.onaudioprocess = null; rec.node.disconnect(); rec.src.disconnect(); if (rec.mute) rec.mute.disconnect(); } } catch (e) {}
    try { if (rec.stream) rec.stream.getTracks().forEach(function (t) { t.stop(); }); } catch (e) {}
    rec.node = null; rec.src = null; rec.stream = null;
  }

  async function transcribe(wav, lang) {
    var fd = new FormData();
    fd.append('file', wav, 'voice.wav');
    fd.append('language', lang || 'auto');
    fd.append('user', state.userId);
    var res;
    try {
      res = await fetch('/stt', { method: 'POST', body: fd });
      if (res.status !== 404 && res.status !== 502 && res.status !== 503) {
        var d = await res.json().catch(function () { return {}; });
        if (!res.ok) { var err = new Error(d.message || ('HTTP ' + res.status)); err.status = res.status; throw err; }
        return { text: String(d.text || '').trim(), language: d.language || '' };
      }
    } catch (e) {
      if (e && e.status) throw e;
    }
    // Fallback: old path through Dify (no language hint).
    var fd2 = new FormData();
    fd2.append('file', wav, 'voice.wav');
    fd2.append('user', state.userId);
    var r2 = await fetch(API + '/audio-to-text', { method: 'POST', body: fd2 });
    var d2 = await r2.json().catch(function () { return {}; });
    if (!r2.ok) throw new Error(d2.message || ('HTTP ' + r2.status));
    return { text: String(d2.text || '').trim(), language: '' };
  }

  async function stopRecording(cancel) {
    if (!rec.active) return;
    rec.active = false;
    clearTimeout(rec.timer);
    // Give the audio thread a moment to deliver the last buffers before tearing down.
    if (!cancel) await new Promise(function (r) { setTimeout(r, 120); });
    releaseRecording();
    var rate = rec.ctx ? rec.ctx.sampleRate : 48000;
    // Release the audio hardware after each recording (also lets iPhone return to normal audio mode).
    try { if (rec.ctx && rec.ctx.state !== 'closed') { var cp = rec.ctx.close(); if (cp && cp.catch) cp.catch(function () {}); } } catch (e) {}
    rec.ctx = null;
    setMicState('idle');
    if (cancel) { voiceStatus(''); return; }
    var all = new Float32Array(rec.length), off = 0;
    rec.chunks.forEach(function (c) { all.set(c, off); off += c.length; });
    rec.chunks = [];
    if (all.length < rate * 0.4) { voiceStatus(''); toast('That was too short. Tap the mic and speak your question.'); return; }
    var pcm = downsample(all, rate, 16000);
    var peak = normalize(pcm);
    if (peak < 0.003) { voiceStatus(''); toast('Sorry, I could not hear anything. Please check the microphone and try again.', 5000); return; }
    var wav = encodeWav(pcm, 16000);
    setMicState('busy');
    voiceStatus('Converting your voice to text…');
    try {
      var out = await transcribe(wav, rec.lang);
      if (!out.text) { toast('Sorry, I could not hear that clearly. Please try again or type your question.'); }
      else {
        out.text = normaliseWhitelion(out.text);
        $('textInput').value = out.text; autoGrow();
        var lang = rec.lang !== 'auto' ? rec.lang : out.language;
        if (!lang || lang === 'auto') lang = scriptLang(out.text);
        var note = { en: 'English', hi: 'Hindi', gu: 'Gujarati' }[lang];
        send(out.text, note && lang !== 'en' ? out.text + '\n\n[Spoken reply: ' + note + ']' : out.text);
      }
    } catch (e) {
      toast(e && e.status === 429 ? 'Many visitors are using voice right now. Please try again in a few seconds.' : 'Voice input failed. Please type your question.');
    }
    setMicState('idle');
    voiceStatus('');
  }

  $('micBtn').addEventListener('click', function () {
    if (state.busy || $('micBtn').classList.contains('busy')) return;
    if (rec.active) { stopRecording(false); return; }
    unlockAudio();
    startRecording();
  });

  /* ---------- Init ---------- */
  state.userId = getUserId();
  state.lead = loadLead();
  if (state.lead && state.lead.name && state.lead.phone) { showChat(); addWelcome(); }
  else { state.lead = null; showStart(); }
  fetch(API + '/parameters?user=' + encodeURIComponent(state.userId)).then(function (r) { return r.json(); }).then(function (p) {
    if (p && p.speech_to_text && p.speech_to_text.enabled === false) { state.sttEnabled = false; $('micBtn').hidden = true; }
  }).catch(function () {});
})();
