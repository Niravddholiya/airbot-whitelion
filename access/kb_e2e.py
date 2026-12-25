#!/usr/bin/env python3
"""Knowledge editor end-to-end test. Run on the server as root: python3 kb_e2e.py [keep]"""
import hashlib, json, secrets, sqlite3, sys, time, urllib.request, urllib.error, uuid
BASE = 'https://airbot.whitelion.in'; DB = '/var/lib/wl-access/access.db'
KEEP = 'keep' in sys.argv
res = []
def check(n, c, x=''):
    res.append(c); print(('PASS ' if c else 'FAIL ') + n + ('' if c else ' | ' + str(x)[:300]))
db = sqlite3.connect(DB, isolation_level=None); db.row_factory = sqlite3.Row
def session_for(pid):
    tok = secrets.token_urlsafe(32)
    db.execute('insert into sessions values(?,?,?,?,?,?)', (hashlib.sha256(tok.encode()).hexdigest(), pid, int(time.time()), int(time.time()) + 7200, 'test', 'kb-e2e'))
    return tok
def req(tok, method, path, body=None, csrf=None, raw=None, ctype=None, origin=BASE):
    h = {'Origin': origin}
    if tok: h['Cookie'] = 'wl_sess=' + tok
    if csrf: h['X-WL-CSRF'] = csrf
    data = None
    if raw is not None: data = raw; h['Content-Type'] = ctype
    elif body is not None: data = json.dumps(body).encode(); h['Content-Type'] = 'application/json'
    r = urllib.request.Request(BASE + path, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(r, timeout=200) as resp: code, txt = resp.status, resp.read().decode()
    except urllib.error.HTTPError as e: code, txt = e.code, e.read().decode()
    try: return code, json.loads(txt)
    except Exception: return code, txt
def csrf_of(tok, path):
    import re
    c, t = req(tok, 'GET', path)
    m = re.search(r'name="csrf" content="([0-9a-f]+)"', t if isinstance(t, str) else '')
    return m.group(1) if m else None
def mp(fields, fname, data, ct):
    bd = 'xx' + uuid.uuid4().hex
    out = b''.join(('--%s\r\nContent-Disposition: form-data; name="%s"\r\n\r\n%s\r\n' % (bd, k, v)).encode() for k, v in fields.items())
    out += ('--%s\r\nContent-Disposition: form-data; name="file"; filename="%s"\r\nContent-Type: %s\r\n\r\n' % (bd, fname, ct)).encode() + data + ('\r\n--%s--\r\n' % bd).encode()
    return out, 'multipart/form-data; boundary=' + bd
DS = '0917b189-0b90-4b52-bbd6-80703448a07b'
admin = db.execute("select id from people where email='nirav@whitelion.in'").fetchone()['id']
atok = session_for(admin); acsrf = csrf_of(atok, '/admin')
check('admin csrf', bool(acsrf))
# throwaway people
code, st = req(atok, 'GET', '/admin/api/state')
G = {g['name']: g['id'] for g in st['groups']}
code, j = req(atok, 'POST', '/admin/api/person', {'name': 'Zz KB Editor', 'email': 'zz-kb-editor@test.invalid', 'group_ids': [G['Channel Partner']]}, acsrf); check('create test editor', code == 200, j)
code, j = req(atok, 'POST', '/admin/api/person', {'name': 'Zz KB Viewer', 'email': 'zz-kb-viewer@test.invalid', 'group_ids': [G['Staff']]}, acsrf); check('create test non-editor', code == 200, j)
st = j['state']; ppl = {p['email']: p['id'] for p in st['people']}
ed, nv = ppl['zz-kb-editor@test.invalid'], ppl['zz-kb-viewer@test.invalid']
airbot = [b for b in st['bots'] if b['slug'] == 'airbot'][0]
orig = dict(airbot)
def save_airbot(extra):
    b = dict(orig); body = {'id': b['id'], 'name': b['name'], 'slug': b['slug'], 'description': b['description'], 'dify_app_id': b['dify_app_id'], 'api_key': '',
        'visibility': b['visibility'], 'enabled': bool(b['enabled']), 'group_ids': b['group_ids'], 'starters': json.loads(b['starters'] or '[]'), 'public_url': b['public_url'],
        'dataset_ids': '\n'.join(b['dataset_list']), 'editor_person_ids': b['editor_person_ids'], 'editor_group_ids': b['editor_group_ids']}
    body.update(extra); return req(atok, 'POST', '/admin/api/bot', body, acsrf)
code, j = save_airbot({'dataset_ids': 'not-a-uuid'}); check('bad dataset id rejected', code == 400, j)
code, j = save_airbot({'dataset_ids': '00000000-0000-4000-8000-000000000000'}); check('unknown dataset id rejected', code == 400, j)
code, j = save_airbot({'editor_person_ids': orig['editor_person_ids'] + [ed]}); check('assign editor on AirBot', code == 200, j)
nb = [b for b in j['state']['bots'] if b['slug'] == 'airbot'][0]
check('AirBot settings unchanged apart from editors', nb['name'] == orig['name'] and nb['starters'] == orig['starters'] and nb['visibility'] == 'public' and nb['dataset_list'] == [DS] and ed in nb['editor_person_ids'], nb)
etok, vtok = session_for(ed), session_for(nv)
code, t = req(etok, 'GET', '/portal'); check('editor sees Update knowledge on My bots', 'Update knowledge' in str(t))
code, t = req(vtok, 'GET', '/portal'); check('non-editor has no Update knowledge section', 'Update knowledge' not in str(t))
ecsrf = csrf_of(etok, '/portal/knowledge/airbot'); check('editor opens knowledge page', bool(ecsrf))
code, t = req(vtok, 'GET', '/portal/knowledge/airbot'); check('non-editor page 403', code == 403)
code, j = req(etok, 'GET', '/kb-api/airbot/docs'); check('editor lists documents', code == 200 and len(j['docs']) >= 24, j)
before = {d['id']: (d['enabled'], d['words']) for d in j['docs']}
code, j = req(vtok, 'GET', '/kb-api/airbot/docs'); check('non-editor list 403', code == 403, j)
code, j = req(None, 'GET', '/kb-api/airbot/docs'); check('signed-out list 401', code == 401, j)
vcsrf = csrf_of(vtok, '/portal')  # none
code, j = req(etok, 'POST', '/kb-api/airbot/text', {'name': 'zz-test x', 'text': 'x'}); check('POST without CSRF refused', code == 403, j)
code, j = req(etok, 'POST', '/kb-api/airbot/text', {'name': 'zz-test x', 'text': 'x'}, ecsrf, origin='https://evil.example'); check('cross-origin POST refused', code == 403, j)
TXT = '# Zz test knowledge document\n\nThe zzkbtestphrase warranty for the imaginary Zz9000 is 42 days.\n\nThis document is temporary and will be deleted.'
code, j = req(etok, 'POST', '/kb-api/airbot/text', {'name': 'zz-test-knowledge-editor', 'text': TXT, 'dataset': DS}, ecsrf); check('editor creates text document', code == 200 and j.get('id'), j)
TD = j.get('id')
def wait(doc, want='completed', limit=90):
    for _ in range(limit):
        c, jj = req(etok, 'GET', '/kb-api/airbot/docs')
        d = [x for x in jj.get('docs', []) if x['id'] == doc]
        if d and d[0]['indexing'] in (want, 'error'): return d[0]
        time.sleep(2)
    return d[0] if d else None
d = wait(TD); check('text doc indexed', d and d['indexing'] == 'completed' and d['words'] > 5 and d['name'] == 'zz-test-knowledge-editor.md' and d['editable'], d)
code, j = req(etok, 'POST', '/kb-api/airbot/doc/%s/%s/text' % (DS, TD), {}, ecsrf); check('load saved text for editing', code == 200 and j['text'] == TXT and j['source'] == 'saved', j)
code, j = req(etok, 'POST', '/kb-api/airbot/text', {'name': 'zz-test-knowledge-editor.md', 'text': TXT + '\n\nEdited line.', 'dataset': DS, 'doc_id': TD}, ecsrf); check('edit text doc', code == 200, j)
d = wait(TD); check('edited doc re-indexed', d and d['indexing'] == 'completed', d)
code, j = req(etok, 'POST', '/kb-api/airbot/doc/%s/%s/status' % (DS, TD), {'enabled': False}, ecsrf); check('disable doc', code == 200, j)
time.sleep(1); d = wait(TD); check('doc shows off', d and not d['enabled'], d)
code, j = req(etok, 'POST', '/kb-api/airbot/doc/%s/%s/status' % (DS, TD), {'enabled': True}, ecsrf); check('enable doc', code == 200, j)
code, j = req(vtok, 'POST', '/kb-api/airbot/doc/%s/%s/delete' % (DS, TD), {}, 'x'); check('non-editor delete 403', code == 403, j)
code, j = req(etok, 'POST', '/kb-api/airbot/doc/%s/%s/delete' % ('11111111-1111-4111-8111-111111111111', TD), {}, ecsrf); check('foreign dataset 403', code == 403, j)
code, j = req(etok, 'POST', '/kb-api/airbot/doc/%s/%s/text' % (DS, [k for k in before][0]), {}, ecsrf); check('load existing doc text (indexed copy)', code == 200 and j['source'] in ('indexed', 'saved') and len(j['text']) > 50, j)
body, ct = mp({'dataset': DS}, 'zz-test-upload.txt', b'Zz test upload file. The zzkbuploadphrase is temporary.\n', 'text/plain')
code, j = req(etok, 'POST', '/kb-api/airbot/upload', raw=body, ctype=ct, csrf=ecsrf); check('upload TXT file', code == 200 and j.get('id'), j)
UD = j.get('id')
pdf = b'%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj 2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj 3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 300 144]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>endobj 4 0 obj<</Length 60>>stream\nBT /F1 14 Tf 20 80 Td (Zz test PDF zzkbpdfphrase temporary) Tj ET\nendstream endobj 5 0 obj<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n'
body, ct = mp({'dataset': DS}, 'zz-test-upload.pdf', pdf, 'application/pdf')
code, j = req(etok, 'POST', '/kb-api/airbot/upload', raw=body, ctype=ct, csrf=ecsrf); check('upload PDF file', code == 200 and j.get('id'), j)
PD = j.get('id')
body, ct = mp({'dataset': DS}, 'evil.exe', b'MZ....', 'application/octet-stream')
code, j = req(etok, 'POST', '/kb-api/airbot/upload', raw=body, ctype=ct, csrf=ecsrf); check('reject .exe', code == 400, j)
body, ct = mp({'dataset': DS}, 'fake.pdf', b'not a pdf', 'application/pdf')
code, j = req(etok, 'POST', '/kb-api/airbot/upload', raw=body, ctype=ct, csrf=ecsrf); check('reject fake PDF', code == 400, j)
body, ct = mp({'dataset': DS}, 'big.txt', b'a' * (15 * 1024 * 1024 + 10), 'text/plain')
code, j = req(etok, 'POST', '/kb-api/airbot/upload', raw=body, ctype=ct, csrf=ecsrf); check('reject >15 MB', code == 413, j)
d1 = wait(UD); check('uploaded TXT indexed', d1 and d1['indexing'] == 'completed', d1)
d2 = wait(PD); check('uploaded PDF indexed', d2 and d2['indexing'] == 'completed', d2)
body, ct = mp({}, 'zz-test-upload-v2.txt', b'Zz test upload file version two. Temporary.\n', 'text/plain')
code, j = req(etok, 'POST', '/kb-api/airbot/doc/%s/%s/replace' % (DS, UD), raw=body, ctype=ct, csrf=ecsrf); check('replace file', code == 200, j)
d1 = wait(UD); check('replaced file re-indexed', d1 and d1['indexing'] == 'completed', d1)
# segment settings equal existing docs
import subprocess
if not KEEP:
    for doc in (TD, UD, PD):
        code, j = req(etok, 'POST', '/kb-api/airbot/doc/%s/%s/delete' % (DS, doc), {}, ecsrf); check('delete test doc', code == 200, j)
    code, j = req(etok, 'GET', '/kb-api/airbot/docs')
    after = {d['id']: (d['enabled'], d['words']) for d in j['docs']}
    check('existing AirBot documents untouched', after == before, (len(after), len(before)))
code, j = req(etok, 'GET', '/kb-api/airbot/log'); acts = [r['action'] for r in j.get('rows', [])]
check('bot log has who/when/action/doc', code == 200 and {'created', 'edited', 'disabled', 'enabled', 'uploaded', 'replaced file'} <= set(acts) and all(r['who_contact'] == 'zz-kb-editor@test.invalid' and 'IST' in r['when'] for r in j['rows'] if r['person_id'] == ed), acts)
code, j = req(atok, 'GET', '/admin/api/kblog'); check('admin knowledge log', code == 200 and len(j['rows']) >= len(acts))
code, j = req(vtok, 'GET', '/admin/api/kblog'); check('non-admin cannot read admin log', code == 403)
json.dump({'editor': ed, 'viewer': nv, 'docs': [TD, UD, PD], 'atok': atok, 'etok': etok}, open('/root/kb-e2e-state.json', 'w'))
print('%d/%d passed' % (sum(res), len(res)))
