import json, urllib.request, time, sys
BASE='http://168.144.119.9'; CODE='mcpRx1Nrj13UHUgf'
def passport():
    r=urllib.request.urlopen(urllib.request.Request(BASE+'/api/passport', headers={'X-App-Code':CODE}), timeout=30)
    return json.loads(r.read())['access_token']
def ask(q, tok=None):
    tok=tok or passport()
    data={'inputs':{},'query':q,'response_mode':'streaming','conversation_id':'','files':[]}
    req=urllib.request.Request(BASE+'/api/chat-messages', data=json.dumps(data).encode(), headers={'Content-Type':'application/json','X-App-Passport':tok,'X-App-Code':CODE}, method='POST')
    ans=''; err=None; t0=time.time()
    try:
        r=urllib.request.urlopen(req, timeout=180)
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
if __name__=='__main__':
    for q in sys.argv[1:]:
        a,e,dt=ask(q); print('Q:',q,'|',dt,'s | err:',e); print(a); print('---')
