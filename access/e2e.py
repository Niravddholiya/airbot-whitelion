#!/usr/bin/env python3
"""End-to-end test for wl-access. Usage: e2e.py BASE HOST SINKFILE [private_bot_key_env]"""
import json, os, re, sys, time, urllib.request, urllib.error, http.cookiejar
BASE, HOST, SINK = sys.argv[1], sys.argv[2], sys.argv[3]
KEY = os.environ.get('TEST_BOT_KEY', '')
ORIGIN = 'http://' + HOST
results = []
def check(name, cond, extra=''):
    results.append((name, bool(cond))); print(('PASS ' if cond else 'FAIL ') + name + (' | ' + str(extra)[:160] if extra and not cond else ''))
class C:
    def __init__(s): s.jar = http.cookiejar.CookieJar(); s.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(s.jar), NoRedir())
    def req(s, method, path, body=None, headers=None, raw=False):
        h = {'Host': HOST, 'Origin': ORIGIN}; h.update(headers or {})
        data = None
        if body is not None: data = json.dumps(body).encode(); h['Content-Type'] = 'application/json'
        r = urllib.request.Request(BASE + path, data=data, method=method, headers=h)
        try: resp = s.op.open(r, timeout=60); code = resp.status; txt = resp.read().decode('utf-8', 'replace'); hd = resp.headers
        except urllib.error.HTTPError as e: code = e.code; txt = e.read().decode('utf-8', 'replace'); hd = e.headers
        if raw: return code, txt, hd
        try: return code, json.loads(txt)
        except Exception: return code, txt
class NoRedir(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k): return None
def code_for(target):
    for _ in range(20):
        try:
            lines = [l.split() for l in open(SINK) if l.strip()]
            m = [l for l in lines if l[2] == target]
            if m: return m[-1][3]
        except FileNotFoundError: pass
        time.sleep(0.3)
def login(c, ch, target, invite='', name=''):
    code, j = c.req('POST', '/auth/otp/send', {'channel': ch, 'target': target, 'invite': invite})
    if code != 200: return code, j
    otp = code_for(target if ch == 'email' else '91' + target[-10:])
    return c.req('POST', '/auth/otp/verify', {'channel': ch, 'target': target, 'code': otp, 'name': name, 'invite': invite, 'next': '/portal'})

open(SINK, 'a').close()
anon = C()
code, txt, _ = anon.req('GET', '/auth/login', raw=True); check('login page 200', code == 200 and 'Sign in' in txt)
code, j = anon.req('POST', '/auth/otp/send', {'channel': 'email', 'target': 'stranger@test.invalid'}); check('unregistered email refused', code == 403, j)
code, j = anon.req('POST', '/auth/otp/send', {'channel': 'email', 'target': 'x@y.com'}, headers={'Origin': 'http://evil.example'}); check('cross-origin OTP send refused', code == 403, j)

adm = C()
code, j = login(adm, 'email', 'admin-test@test.invalid'); check('admin email OTP sign-in', code == 200 and j.get('ok'), j)
code, txt, _ = adm.req('GET', '/admin', raw=True); check('admin panel 200', code == 200 and 'csrf' in txt)
csrf = re.search(r'name="csrf" content="([0-9a-f]+)"', txt).group(1)
H = {'X-WL-CSRF': csrf}
code, st = adm.req('GET', '/admin/api/state'); check('admin state', code == 200 and len(st['groups']) >= 5, st)
code, j = adm.req('POST', '/admin/api/invite', {'group_id': 1, 'expires': '2027-01-31'}); check('admin POST without CSRF refused', code == 403)
G = {g['name']: g['id'] for g in st['groups']}
code, j = adm.req('POST', '/admin/api/bot', {'name': 'Zz Test Private Bot', 'slug': 'zz-test-private', 'description': 'temporary test', 'api_key': KEY, 'visibility': 'private', 'enabled': True, 'group_ids': [G['Electrician']]}, H)
check('create private bot', code == 200, j); BOT = j.get('id')
code, j = adm.req('POST', '/admin/api/invite', {'group_id': G['Electrician'], 'label': 'zz test needs approval', 'expires': '2027-01-31', 'max_uses': '5', 'auto_approve': False}, H)
check('create invite (needs approval)', code == 200 and '/join/' in j.get('url', ''), j); INV1 = j['url'].rsplit('/', 1)[1]; INV1ID = j['id']
code, j = adm.req('POST', '/admin/api/invite', {'group_id': G['Channel Partner'], 'label': 'zz test auto', 'expires': '2027-01-31', 'auto_approve': True}, H)
check('create invite (auto-approve)', code == 200, j); INV2 = j['url'].rsplit('/', 1)[1]

ua = C()
code, txt, _ = ua.req('GET', '/join/' + INV1, raw=True); check('invite page shows group', code == 200 and 'Join Electrician' in txt)
code, j = login(ua, 'email', 'usera@test.invalid', INV1, ''); check('new user without name asked for name', code == 400 and j.get('needName'), j)
code, j = ua.req('POST', '/auth/otp/send', {'channel': 'email', 'target': 'usera@test.invalid', 'invite': INV1})
otp = code_for('usera@test.invalid')
bad = '000000' if otp != '000000' else '111111'
code, j = ua.req('POST', '/auth/otp/verify', {'channel': 'email', 'target': 'usera@test.invalid', 'code': bad, 'name': 'Zz Test Electrician', 'invite': INV1})
check('wrong code rejected', code == 400 and 'tries left' in j.get('error', ''), j)
time.sleep(1.1)
code, j = ua.req('POST', '/auth/otp/verify', {'channel': 'email', 'target': 'usera@test.invalid', 'code': otp, 'name': 'Zz Test Electrician', 'invite': INV1})
check('invite sign-up via email OTP', code == 200 and j.get('ok'), j)
code, txt, _ = ua.req('GET', '/portal', raw=True); check('pending user sees waiting note', code == 200 and 'Waiting for approval' in txt)
code, st = adm.req('GET', '/admin/api/state')
pa = [p for p in st['people'] if p['email'] == 'usera@test.invalid']
check('auto-entered in panel as pending with group + join date', pa and pa[0]['status'] == 'pending' and pa[0]['groups'][0]['name'] == 'Electrician' and pa[0]['joined'], pa)
code, j = ua.req('GET', '/bot-api/zz-test-private/parameters?user=x'); check('pending user blocked from private bot', code == 403, j)
code, j = anon.req('GET', '/bot-api/zz-test-private/parameters?user=x'); check('signed-out blocked from private bot', code == 401, j)
code, j = adm.req('POST', '/admin/api/person/approve', {'id': pa[0]['id']}, H); check('admin approves', code == 200, j)
code, txt, _ = ua.req('GET', '/portal', raw=True); check('approved user sees private bot in My bots', 'Zz Test Private Bot' in txt and 'Waiting for approval' not in txt)
code, j = ua.req('GET', '/bot-api/zz-test-private/parameters?user=x'); check('approved user can reach private bot', code == 200 and isinstance(j, dict), str(j)[:120])
code, txt, _ = ua.req('GET', '/portal/chat/zz-test-private', raw=True); check('private chat page', code == 200 and 'WL_BOT' in txt and '/portal/assets/chat.js' in txt)
code, txt, _ = ua.req('POST', '/bot-api/zz-test-private/chat-messages', {'inputs': {'name': 'Test', 'phone': ''}, 'query': 'In one short sentence, what is AirQube?', 'response_mode': 'streaming', 'user': 'spoof-user', 'conversation_id': ''}, raw=True)
check('private chat streams an answer', code == 200 and 'message' in txt and 'data:' in txt, txt[:200])
code, j = ua.req('GET', '/bot-api/zz-test-private/conversations?user=spoof-user&limit=5')
check('conversations scoped to the signed-in person', code == 200 and len(j.get('data', [])) >= 1, str(j)[:160])

ub = C()
code, j = login(ub, 'email', 'userb@test.invalid', INV2, 'Zz Test Partner'); check('auto-approve invite sign-up', code == 200, j)
code, j = ub.req('GET', '/bot-api/zz-test-private/parameters?user=x'); check('other group blocked from private bot', code == 403, j)
code, j = ub.req('GET', '/bot-api/airbot/parameters?user=x'); check('public AirBot via portal proxy', code == 200, str(j)[:100])
code, st = adm.req('GET', '/admin/api/state'); pb = [p for p in st['people'] if p['email'] == 'userb@test.invalid']
check('auto-approved person active in Channel Partner', pb and pb[0]['status'] == 'active' and pb[0]['groups'][0]['name'] == 'Channel Partner', pb)

for i in range(3): anon.req('POST', '/auth/otp/send', {'channel': 'email', 'target': 'usera@test.invalid'})
code, j = anon.req('POST', '/auth/otp/send', {'channel': 'email', 'target': 'usera@test.invalid'}); check('OTP send rate limit', code == 429, j)

code, j = adm.req('POST', '/admin/api/person/remove', {'id': pa[0]['id']}, H); check('remove person', code == 200, j)
code, j = ua.req('GET', '/bot-api/zz-test-private/parameters?user=x'); check('removed person loses access', code == 401, j)
code, j = adm.req('POST', '/admin/api/invite/revoke', {'id': INV1ID}, H); check('revoke invite', code == 200)
code, txt, _ = anon.req('GET', '/join/' + INV1, raw=True); check('revoked link refused', code == 410)
code, txt, _ = anon.req('GET', '/', raw=True); check('public AirBot page still 200', code == 200 and 'AirBot by Whitelion' in txt)
code, j = anon.req('GET', '/api-proxy/parameters?user=e2e'); check('public AirBot API still works', code == 200, str(j)[:100])
code, txt, _ = ua.req('GET', '/admin', raw=True); check('non-admin cannot open /admin', code in (302, 403))
print('\n%d/%d passed' % (sum(1 for _, ok in results if ok), len(results)))
json.dump({'bot': BOT, 'people': [p['id'] for p in st['people'] if (p['email'] or '').endswith('@test.invalid')]}, open('/tmp/e2e-ids.json', 'w'))
