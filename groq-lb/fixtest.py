import json, urllib.request, time, sys
from concurrent.futures import ThreadPoolExecutor
KEY=open('/workspace/airqube-bot/dify-app-api-key.txt').read().strip()
def ask(q):
    data={'inputs':{'name':'Load Test','phone':'9999999999'},'query':q,'response_mode':'streaming','conversation_id':'','user':'Load Test'}
    req=urllib.request.Request('http://168.144.119.9/api-proxy/chat-messages', data=json.dumps(data).encode(), headers={'Content-Type':'application/json','Authorization':'Bearer '+KEY}, method='POST')
    ans=''; err=None; t0=time.time(); mid=None; usage=None; events=set()
    try:
        r=urllib.request.urlopen(req, timeout=240)
        for line in r:
            line=line.decode().strip()
            if not line.startswith('data:'): continue
            try: ev=json.loads(line[5:])
            except: continue
            events.add(ev.get('event'))
            mid = mid or ev.get('message_id')
            if ev.get('event') in ('message','agent_message'):
                ans+=ev.get('answer','')
            elif ev.get('event')=='message_end':
                usage=(ev.get('metadata') or {}).get('usage')
            elif ev.get('event')=='error': err=ev.get('message')
    except urllib.error.HTTPError as e:
        err=f'HTTP {e.code}: '+e.read().decode()[:300]
    except Exception as e:
        err=repr(e)
    u=usage or {}
    return {'q':q,'message_id':mid,'empty':not ans.strip(),'err':err,'secs':round(time.time()-t0,2),'len':len(ans),
            'prompt_tokens':u.get('prompt_tokens'),'completion_tokens':u.get('completion_tokens'),'total_tokens':u.get('total_tokens'),
            'answer':ans[:200]}
mode=sys.argv[1]; out=sys.argv[2]
if mode=='repeat':
    res=[]
    for i in range(3):
        for q in ["Is Zigbee as good as KNX?","What is BLE used for in AirQube?"]:
            res.append(ask(q))
else:
    QS=["What is the warranty on AirQube products?","Is a neutral wire required for AirQube installation?","How can I unlock the AirLock smart lock?","Is Zigbee as good as KNX?","What is the difference between Wi-Fi and Zigbee for home automation?","What does AirGateway G1 Pro do?","Tell me about AirDriver lighting.","What is AirSensor used for?","How does the AirCurtain work?","What is AirBlaster?","Can I control AirQube from the AirHome Pro app?","What is BLE used for in AirQube?"]
    T0=time.time()
    with ThreadPoolExecutor(12) as ex: res=list(ex.map(ask, QS))
    print('wall', round(time.time()-T0,2))
json.dump(res, open(out,'w'), indent=1, ensure_ascii=False)
print('n',len(res),'empty',sum(r['empty'] for r in res),'errors',sum(1 for r in res if r['err']))
for r in res: print(r['empty'], r['err'], r['secs'], 'len',r['len'], 'tok',r['prompt_tokens'],r['completion_tokens'],r['total_tokens'], '|', r['q'][:40], '|', r['answer'][:60].replace('\n',' '))
