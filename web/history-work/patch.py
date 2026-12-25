import re, pathlib
d = pathlib.Path('/workspace/airqube-bot/web/history-work')

# ---------- index.html ----------
h = (d/'index.html').read_text()
old_btn = '''    <button id="newChat" class="btn-new" type="button" aria-label="Start a new chat">'''
assert old_btn in h
h = h.replace(old_btn, '''    <div class="hdr-actions">
    <button id="historyBtn" class="btn-hdr btn-hist" type="button" aria-label="Previous chats" aria-haspopup="dialog" aria-controls="historyPanel" aria-expanded="false" title="Previous chats">
      <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3.5 12a8.5 8.5 0 1 0 2.6-6.1M3.5 4.5V9H8" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/><path d="M12 8v4.3l2.8 1.7" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg>
      <span>Previous chats</span>
    </button>
    <button id="newChat" class="btn-hdr btn-new" type="button" aria-label="Start a new chat" title="New chat">
      <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5v14M5 12h14" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"/></svg>
      <span>New chat</span>
    </button>
    </div>''', 1)
# remove the original new chat button body (now duplicated)
h = h.replace('''    </div>
      <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5v14M5 12h14" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"/></svg>
      <span>New chat</span>
    </button>
  </header>''', '''    </div>
  </header>''', 1)
panel = '''<div id="historyOverlay" class="hist-overlay" hidden></div>
<aside id="historyPanel" class="hist-panel" role="dialog" aria-modal="true" aria-labelledby="historyTitle" hidden>
  <div class="hist-head">
    <h2 id="historyTitle">Previous chats</h2>
    <button id="historyClose" class="hist-close" type="button" aria-label="Close previous chats">
      <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"/></svg>
    </button>
  </div>
  <p class="hist-note">Chats from this device only.</p>
  <div id="historyList" class="hist-list" aria-live="polite"></div>
</aside>
'''
h = h.replace('<div id="toast" class="toast"', panel + '<div id="toast" class="toast"', 1)
(d/'index.html').write_text(h)

# ---------- app.js ----------
j = (d/'app.js').read_text()

# lead persistence: sessionStorage -> localStorage (migrate old session lead)
old_submit = "    var ss = storage('sessionStorage'); if (ss) ss.setItem(STORE_LEAD, JSON.stringify(state.lead));"
assert old_submit in j
j = j.replace(old_submit, "    saveLead(state.lead);", 1)

old_init = """  var ss = storage('sessionStorage');
  try { var saved = ss && ss.getItem(STORE_LEAD); if (saved) state.lead = JSON.parse(saved); } catch (e) {}
  if (state.lead && state.lead.name && state.lead.phone) { showChat(); addWelcome(); }
  else { showStart(); }"""
assert old_init in j
j = j.replace(old_init, """  state.lead = loadLead();
  if (state.lead && state.lead.name && state.lead.phone) { showChat(); addWelcome(); }
  else { state.lead = null; showStart(); }""", 1)

lead_fns = """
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
"""
j = j.replace("  /* ---------- Lead form ---------- */", lead_fns + "\n  /* ---------- Lead form ---------- */", 1)

history_js = r"""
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
      t.textContent = String(c.name || '').trim() || 'Chat';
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
        if (m.query) addMessage('user', m.query);
        if (m.answer) addMessage('bot', m.answer);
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
"""
j = j.replace("  /* ---------- Chat streaming ---------- */", history_js + "\n  /* ---------- Chat streaming ---------- */", 1)

# new chat closes history if open
j = j.replace("""  $('newChat').addEventListener('click', function () {
    stopRecording(true);""", """  $('newChat').addEventListener('click', function () {
    closeHistory();
    stopRecording(true);""", 1)
(d/'app.js').write_text(j)

# ---------- app.css ----------
c = (d/'app.css').read_text()
c = c.replace(".btn-new{", ".btn-hdr{", 1)
c = c.replace(".btn-new svg{", ".btn-hdr svg{", 1)
c = c.replace(".btn-new:focus-visible", ".btn-hdr:focus-visible,.hist-close:focus-visible,.hist-open:focus-visible,.hist-del:focus-visible", 1)
c = c.replace("[hidden]{display:none !important}", r"""/* Header actions */
.hdr-actions{display:flex;align-items:center;gap:6px;flex:0 0 auto}
.btn-hdr{white-space:nowrap;flex:0 0 auto}
.btn-hist{background:transparent;color:#fff;border:2px solid #fff}
.btn-hist:hover{background:rgba(255,255,255,.12)}

/* History panel */
body.hist-lock{overflow:hidden}
.hist-overlay{position:fixed;inset:0;background:rgba(34,35,33,.55);z-index:60}
.hist-panel{position:fixed;top:0;right:0;bottom:0;width:min(380px,92vw);background:var(--ivory);z-index:61;display:flex;flex-direction:column;box-shadow:-6px 0 24px rgba(34,35,33,.3);animation:slidein .18s ease-out}
@keyframes slidein{from{transform:translateX(100%)}to{transform:translateX(0)}}
.hist-head{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:14px 12px 14px 18px;padding-top:calc(14px + env(safe-area-inset-top));background:var(--brown);color:#fff;border-bottom:3px solid var(--brass)}
.hist-head h2{margin:0;font-family:'Fraunces','Manrope',serif;font-size:20px;font-weight:600;color:#fff}
.hist-close{width:44px;height:44px;border-radius:50%;border:2px solid #fff;background:transparent;color:#fff;display:inline-flex;align-items:center;justify-content:center;cursor:pointer}
.hist-close svg{width:22px;height:22px}
.hist-note{margin:0;padding:10px 18px;color:var(--muted);font-size:14px;font-weight:600;border-bottom:1px solid var(--line)}
.hist-list{flex:1 1 auto;overflow-y:auto;-webkit-overflow-scrolling:touch;padding:10px 10px calc(16px + env(safe-area-inset-bottom))}
.hist-items{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:8px}
.hist-item{display:flex;align-items:stretch;background:#fff;border:1px solid var(--line);border-radius:14px;overflow:hidden}
.hist-item.current{border:2px solid var(--brown);background:#FBF8F3}
.hist-open{flex:1 1 auto;min-width:0;display:flex;flex-direction:column;align-items:flex-start;gap:3px;text-align:left;background:transparent;border:0;padding:12px 12px 12px 14px;cursor:pointer}
.hist-open:hover{background:var(--sand)}
.hist-title{font-weight:700;font-size:15.5px;color:var(--charcoal);display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;overflow-wrap:anywhere}
.hist-date{font-size:13.5px;font-weight:600;color:var(--muted)}
.hist-del{flex:0 0 auto;min-width:48px;border:0;border-left:1px solid var(--line);background:transparent;color:var(--brown);display:inline-flex;align-items:center;justify-content:center;cursor:pointer;padding:0 8px;font-weight:800;font-size:13px}
.hist-del svg{width:20px;height:20px}
.hist-del.confirm{background:#9E2A1E;color:#fff;padding:0 10px}
.hist-msg{margin:26px 12px 4px;text-align:center;font-weight:700;font-size:17px;color:var(--charcoal)}
.hist-msg.err-text{color:#9E2A1E}
.hist-sub{margin:0 12px 14px;text-align:center;color:var(--muted);font-size:15px}
.hist-start{display:block;width:auto;margin:10px auto;padding:12px 20px}

@media (max-width: 560px){
  .hdr{flex-wrap:wrap;row-gap:8px;padding:8px 10px;padding-top:calc(8px + env(safe-area-inset-top))}
  .hdr-logo{width:34px;height:34px}
  .hdr-title{font-size:19px}
  .hdr-actions{flex:1 0 100%;justify-content:flex-end}
  .btn-hdr{padding:8px 14px;font-size:14px;min-height:40px}
}

[hidden]{display:none !important}""", 1)
(d/'app.css').write_text(c)
print("patched")
