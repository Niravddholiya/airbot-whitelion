import json
from playwright.sync_api import sync_playwright
OUT = '/workspace/airqube-bot/screens/custom/'
res = {}
with sync_playwright() as p:
    b = p.chromium.launch(executable_path='/usr/bin/google-chrome', headless=True)
    ctx = b.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
    page = ctx.new_page()
    page.goto('http://168.144.119.9/'); page.wait_for_load_state('networkidle')
    page.evaluate("() => { localStorage.setItem('wl_airbot_user_id', 'web-u-my1z7ato-3i0pd4u5'); localStorage.setItem('wl_airbot_lead', JSON.stringify({name:'Test Visitor', phone:'9876543210'})); }")
    page.reload(); page.wait_for_load_state('networkidle')
    res['skipped_form'] = not page.is_visible('#startView')
    page.click('#historyBtn'); page.wait_for_selector('.hist-item')
    res['before'] = page.locator('.hist-item').count()
    # delete the AirLock chat (not the current one)
    li = page.locator('.hist-item', has_text='AirLock')
    li.locator('.hist-del').click(); page.wait_for_timeout(300)
    res['confirm_label'] = li.locator('.hist-del').inner_text()
    page.screenshot(path=OUT + '24-history-delete-confirm.png')
    li.locator('.hist-del').click(); page.wait_for_timeout(2000)
    res['after'] = page.locator('.hist-item').count()
    res['remaining'] = [page.locator('.hist-item').nth(i).inner_text().replace('\n',' | ') for i in range(res['after'])]
    page.screenshot(path=OUT + '25-history-after-delete.png')
    b.close()
print(json.dumps(res, indent=2, ensure_ascii=False))
