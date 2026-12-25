import json, sqlite3, urllib.request
st = json.load(open('/root/kb-e2e-state.json'))
env = dict(l.strip().split('=', 1) for l in open('/etc/wl-access/env') if '=' in l)
K = env['DIFY_DATASET_API_KEY']; DS = '0917b189-0b90-4b52-bbd6-80703448a07b'
def call(m, path):
    r = urllib.request.Request('http://127.0.0.1:8080/v1' + path, method=m, headers={'Authorization': 'Bearer ' + K})
    try:
        with urllib.request.urlopen(r, timeout=60) as x: return x.status, json.loads(x.read() or b'{}')
    except urllib.error.HTTPError as e: return e.code, {}
s, j = call('GET', '/datasets/%s/documents?limit=100' % DS)
docs = j['data']
for d in docs:
    if d['name'].startswith('zz-test'):
        s2, dd = call('GET', '/datasets/%s/documents/%s?metadata=without' % (DS, d['id']))
        print('test doc', d['name'], 'rule', json.dumps((dd.get('dataset_process_rule') or {}).get('rules', {}).get('segmentation')), 'form', dd.get('doc_form'))
        print('  delete', call('DELETE', '/datasets/%s/documents/%s' % (DS, d['id']))[0])
s, j = call('GET', '/datasets/%s/documents?limit=100' % DS)
print('docs now', len(j['data']), 'disabled:', [d['name'] for d in j['data'] if not d['enabled']], 'not completed:', [d['name'] for d in j['data'] if d['indexing_status'] != 'completed'])
c = sqlite3.connect('/var/lib/wl-access/access.db'); c.execute('pragma foreign_keys=on')
print('editors removed', c.execute('delete from bot_editors where person_id in (?,?)', (st['editor'], st['viewer'])).rowcount)
print('people removed', c.execute("delete from people where email like 'zz-kb-%@test.invalid'").rowcount)
print('kb_texts removed', c.execute("delete from kb_texts where name like 'zz-test%'").rowcount)
print('log rows removed', c.execute("delete from kb_log where who_contact like '%@test.invalid' or doc_name like 'zz-test%'").rowcount)
print('sessions removed', c.execute("delete from sessions where ua='kb-e2e'").rowcount)
c.execute("delete from audit where detail like '%zz-kb-%' or detail like '%Zz KB%' or actor like '%@test.invalid'")
c.commit()
print('bot_editors left', c.execute('select * from bot_editors').fetchall(), 'kb_log left', c.execute('select count(*) from kb_log').fetchone())
print('airbot', c.execute("select slug,visibility,enabled,dataset_ids,length(api_key)>0 from bots").fetchall())
