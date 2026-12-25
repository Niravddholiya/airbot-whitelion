import json, subprocess, time
from playwright.sync_api import sync_playwright
BASE = 'https://airbot.whitelion.in'; OUT = '/workspace/airqube-bot/screens/access/'
st = json.loads(subprocess.run(['ssh', '-i', '/workspace/airqube-bot/ssh/id_ed25519', 'root@168.144.119.9', 'cat /root/kb-e2e-state.json'], capture_output=True, text=True).stdout)
dev = dict(viewport={'width': 390, 'height': 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
def ctx(b, tok):
    c = b.new_context(**dev); c.add_cookies([{'name': 'wl_sess', 'value': tok, 'domain': 'airbot.whitelion.in', 'path': '/', 'secure': True, 'httpOnly': True}]); return c
DOC = '# Zz test: price list note\n\nThis is a temporary test document for the screenshot.\n\n## Q08 dealer note\n- Example line one.\n- Example line two.'
with sync_playwright() as p:
    b = p.chromium.launch()
    e = ctx(b, st['etok']).new_page()
    e.goto(BASE + '/portal'); e.wait_for_load_state('networkidle'); e.screenshot(path=OUT + 'kb-my-bots.png', full_page=True)
    e.goto(BASE + '/portal/knowledge/airbot'); e.wait_for_selector('.item .pill')
    csrf = e.get_attribute('meta[name=csrf]', 'content')
    r = e.evaluate('''async ([c,t])=>{const r=await fetch('/kb-api/airbot/text',{method:'POST',headers:{'Content-Type':'application/json','X-WL-CSRF':c},body:JSON.stringify({name:'zz-test-price-note.md',text:t})});return await r.json()}''', [csrf, DOC])
    json.dump({'shotdoc': r.get('id')}, open('/tmp/kb-shotdoc.json', 'w'))
    e.reload(); e.wait_for_selector('.item .pill'); time.sleep(0.3)
    e.screenshot(path=OUT + 'kb-update-knowledge-indexing.png')
    for _ in range(40):
        if 'Indexing' not in e.inner_text('#kb') and 'Queued' not in e.inner_text('#kb'): break
        time.sleep(1.5)
    e.screenshot(path=OUT + 'kb-update-knowledge.png')
    e.click('[data-act=edit] >> nth=0'); e.wait_for_selector('.kb-text'); time.sleep(0.4); e.screenshot(path=OUT + 'kb-edit-document.png')
    e.click('#mClose'); e.click('[data-act=del] >> nth=0'); e.wait_for_selector('#mf'); time.sleep(0.3); e.screenshot(path=OUT + 'kb-delete-confirm.png'); e.click('#mClose')
    e.click('[data-tab=log]'); e.wait_for_selector('.item'); time.sleep(0.3); e.screenshot(path=OUT + 'kb-change-log.png', full_page=True)
    a = ctx(b, st['atok']).new_page()
    a.goto(BASE + '/admin#bots'); a.wait_for_selector('.item'); time.sleep(0.3); a.screenshot(path=OUT + 'kb-admin-bots.png')
    a.click('[data-act=editBot] >> nth=0'); a.wait_for_selector('#kbSettings'); a.eval_on_selector('#kbSettings', 'el=>el.scrollIntoView()'); time.sleep(0.4)
    a.screenshot(path=OUT + 'kb-bot-editor-settings.png'); a.click('#mClose')
    a.click('[data-tab=kblog]'); a.wait_for_selector('.item'); time.sleep(0.3); a.screenshot(path=OUT + 'kb-admin-knowledge-log.png', full_page=True)
    b.close()
print('done')
