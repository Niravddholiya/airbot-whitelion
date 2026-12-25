import sys, json, urllib.request, time
sys.path.insert(0,'/workspace/airqube-bot')
import dify_client as dc
def stream(path, data, headers):
    ck=dc.cookies(); h={'Content-Type':'application/json'}
    if ck.get('csrf_token'): h['X-CSRF-Token']=ck['csrf_token']
    h.update(headers)
    req=urllib.request.Request(dc.BASE+path, data=json.dumps(data).encode(), headers=h, method='POST')
    ans=''; err=None; t0=time.time()
    try:
        r=dc.op.open(req, timeout=180)
        for line in r:
            line=line.decode().strip()
            if not line.startswith('data:'): continue
            try: ev=json.loads(line[5:])
            except: continue
            if ev.get('event') in ('message','agent_message'): ans+=ev.get('answer','')
            elif ev.get('event')=='error': err=ev.get('message')
    except urllib.error.HTTPError as e:
        err=f'HTTP {e.code}: '+e.read().decode()[:300]
    return ans, err, round(time.time()-t0,1)
