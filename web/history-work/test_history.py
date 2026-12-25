import json, time, sys
from playwright.sync_api import sync_playwright
URL = 'http://168.144.119.9/'
OUT = '/workspace/airqube-bot/screens/custom/'
res = {}
def wait_answer(page, n_before):
    # wait until bot bubbles count grows and typing indicator gone and not busy
    page.wait_for_function("""(n) => {
        const bots = document.querySelectorAll('#messages .bubble.bot');
        return bots.length > n && !document.querySelector('.typing') && !document.getElementById('sendBtn').disabled;
    }""", arg=n_before, timeout=90000)
    page.wait_for_timeout(800)

with sync_playwright() as p:
    b = p.chromium.launch(executable_path='/usr/bin/google-chrome', headless=True)
    ctx = b.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
    page = ctx.new_page()
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    reqs = []
    page.on('request', lambda r: reqs.append((r.method, r.url)) if '/api-proxy/' in r.url else None)
    page.goto(URL); page.wait_for_load_state('networkidle')
    res['form_visible_first'] = page.is_visible('#startView')
    page.screenshot(path=OUT + '19-history-header.png')
    res['header_title'] = page.inner_text('.hdr-title')
    res['history_btn_visible'] = page.is_visible('#historyBtn')

    # empty state check on fresh device
    page.click('#historyBtn'); page.wait_for_timeout(1500)
    res['empty_state_text'] = page.inner_text('#historyList').strip()
    page.screenshot(path=OUT + '22-history-empty.png')
    page.click('#historyClose')

    page.fill('#nameInput', 'Test Visitor'); page.fill('#phoneInput', '9876543210')
    page.click('#startForm button[type=submit]')
    page.wait_for_selector('#chatView:not([hidden])')
    ls = page.evaluate("() => ({user: localStorage.getItem('wl_airbot_user_id'), lead: localStorage.getItem('wl_airbot_lead')})")
    res['localStorage_after_form'] = ls

    nb = page.locator('#messages .bubble.bot').count()
    page.fill('#textInput', 'What is the warranty on AirQube products?'); page.click('#sendBtn')
    wait_answer(page, nb)
    convA = page.evaluate("() => window.__conv || null")

    page.click('#newChat'); page.wait_for_timeout(500)
    nb = page.locator('#messages .bubble.bot').count()
    page.fill('#textInput', 'How can I unlock the AirLock smart lock?'); page.click('#sendBtn')
    wait_answer(page, nb)
    chatB_text = page.inner_text('#messages')

    # reload
    page.reload(); page.wait_for_load_state('networkidle'); page.wait_for_timeout(800)
    res['form_visible_after_reload'] = page.is_visible('#startView')
    res['chat_visible_after_reload'] = page.is_visible('#chatView')
    res['initials_after_reload'] = None
    res['localStorage_after_reload'] = page.evaluate("() => ({user: localStorage.getItem('wl_airbot_user_id'), lead: localStorage.getItem('wl_airbot_lead')})")

    page.click('#historyBtn'); page.wait_for_selector('.hist-item', timeout=15000); page.wait_for_timeout(600)
    items = page.locator('.hist-item')
    res['history_count'] = items.count()
    res['history_items'] = [items.nth(i).inner_text().replace('\n', ' | ') for i in range(items.count())]
    page.screenshot(path=OUT + '20-history-panel.png')

    # older chat = last in list (newest first)
    older = items.nth(items.count() - 1)
    older_title = older.locator('.hist-title').inner_text()
    older_id = older.locator('.hist-open').get_attribute('data-id')
    res['older_selected'] = {'title': older_title, 'id': older_id}
    older.locator('.hist-open').click()
    page.wait_for_function("() => document.getElementById('historyPanel').hidden", timeout=20000)
    page.wait_for_timeout(800)
    opened = page.inner_text('#messages')
    res['opened_chat_text'] = opened
    res['opened_has_warranty_q'] = 'warranty' in opened.lower()
    res['opened_has_airlock_q'] = 'airlock' in opened.lower()
    res['panel_closed_after_select'] = page.evaluate("() => document.getElementById('historyPanel').hidden")
    res['chat_visible_after_select'] = page.is_visible('#chatView')
    page.screenshot(path=OUT + '21-history-opened.png')

    # follow-up
    sent = []
    page.on('request', lambda r: sent.append(r.post_data) if r.url.endswith('/chat-messages') and r.method == 'POST' else None)
    nb = page.locator('#messages .bubble.bot').count()
    page.fill('#textInput', 'Is the warranty valid if I bought it online?'); page.click('#sendBtn')
    wait_answer(page, nb)
    res['followup_request_conversation_id'] = json.loads(sent[-1]).get('conversation_id') if sent else None
    res['followup_same_conversation'] = res['followup_request_conversation_id'] == older_id
    res['after_followup_text'] = page.inner_text('#messages')
    page.screenshot(path=OUT + '23-history-followup.png')

    # check history marks current
    page.click('#historyBtn'); page.wait_for_selector('.hist-item'); page.wait_for_timeout(500)
    res['history_after_followup'] = [page.locator('.hist-item').nth(i).inner_text().replace('\n', ' | ') for i in range(page.locator('.hist-item').count())]
    page.click('#historyClose')

    # second device must not see these chats
    ctx2 = b.new_context(viewport={'width': 390, 'height': 844})
    p2 = ctx2.new_page(); p2.goto(URL); p2.wait_for_load_state('networkidle')
    p2.click('#historyBtn'); p2.wait_for_timeout(1500)
    res['other_device_history'] = p2.inner_text('#historyList').strip()
    uid2 = p2.evaluate("() => localStorage.getItem('wl_airbot_user_id')")
    r = p2.evaluate("""async (cid) => { const u = localStorage.getItem('wl_airbot_user_id'); const r = await fetch('/api-proxy/messages?conversation_id=' + cid + '&user=' + u); return r.status; }""", older_id)
    res['other_device_read_first_device_chat_status'] = r
    r = p2.evaluate("""async (cid) => { const u = localStorage.getItem('wl_airbot_user_id'); const r = await fetch('/api-proxy/conversations/' + cid, {method:'DELETE', headers:{'Content-Type':'application/json'}, body: JSON.stringify({user:u})}); return r.status; }""", older_id)
    res['other_device_delete_first_device_chat_status'] = r
    ctx2.close()

    # branding check
    html = page.content()
    res['dify_mentions'] = html.lower().count('dify')
    res['page_errors'] = errors
    res['api_requests'] = sorted(set(m + ' ' + u.split('/api-proxy')[1].split('?')[0] for m, u in reqs))
    res['user_id'] = json.loads(res['localStorage_after_form']['user'] and json.dumps(res['localStorage_after_form']['user']))
    b.close()
json.dump(res, open('/workspace/airqube-bot/web/history-work/test-history-results.json', 'w'), indent=2, ensure_ascii=False)
print(json.dumps(res, indent=2, ensure_ascii=False))
