import json, urllib.request, http.cookiejar, re, base64, os
BASE=os.environ.get('DIFY_BASE','http://168.144.119.9')
cj=http.cookiejar.CookieJar()
op=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
def cookies(): return {c.name:c.value for c in cj}
def call(method, path, data=None, headers=None, raw=False, timeout=120):
    h={}
    if not raw: h['Content-Type']='application/json'
    ck=cookies()
    if ck.get('csrf_token') or ck.get('__Host-csrf_token'):
        h['X-CSRF-Token']=ck.get('csrf_token') or ck.get('__Host-csrf_token')
    h.update(headers or {})
    body = data if raw else (json.dumps(data).encode() if data is not None else None)
    req=urllib.request.Request(BASE+path, data=body, headers=h, method=method)
    try:
        r=op.open(req, timeout=timeout); t=r.read().decode(); return r.status, t
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()
def login():
    pw=re.search(r'Password: (.*)', open('/workspace/airqube-bot/dify-admin.txt').read()).group(1).strip()
    return call('POST','/console/api/login', {'email':'nirav@whitelion.in','password':base64.b64encode(pw.encode()).decode(),'language':'en-US','remember_me':True})
