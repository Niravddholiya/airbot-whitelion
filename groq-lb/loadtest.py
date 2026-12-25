import json, urllib.request, time, sys
from concurrent.futures import ThreadPoolExecutor
KEY=open('/workspace/airqube-bot/dify-app-api-key.txt').read().strip()
QS=["What is the warranty on AirQube products?","Is a neutral wire required for AirQube installation?","How can I unlock the AirLock smart lock?","Is Zigbee as good as KNX?","What is the difference between Wi-Fi and Zigbee for home automation?","What does AirGateway G1 Pro do?","Tell me about AirDriver lighting.","What is AirSensor used for?","How does the AirCurtain work?","What is AirBlaster?","Can I control AirQube from the AirHome Pro app?","What is BLE used for in AirQube?","AirQube क्या है?","What is AirRemote?","Which AirQube products have a 5-year warranty?"]
def ask(i):
    q=QS[i%len(QS)]
    data={'inputs':{'name':'Load Test','phone':'9999999999'},'query':q,'response_mode':'streaming','conversation_id':'','user':'Load Test'}
    req=urllib.request.Request('http://168.144.119.9/api-proxy/chat-messages', data=json.dumps(data).encode(), headers={'Content-Type':'application/json','Authorization':'Bearer '+KEY}, method='POST')
    ans=''; err=None; t0=time.time(); ttfb=None; chunks=0
    try:
        r=urllib.request.urlopen(req, timeout=240)
        for line in r:
            line=line.decode().strip()
            if not line.startswith('data:'): continue
            try: ev=json.loads(line[5:])
            except: continue
            if ev.get('event') in ('message','agent_message'):
                if ttfb is None: ttfb=round(time.time()-t0,2)
                chunks+=1; ans+=ev.get('answer','')
            elif ev.get('event')=='error': err=ev.get('message')
    except urllib.error.HTTPError as e:
        err=f'HTTP {e.code}: '+e.read().decode()[:300]
    except Exception as e:
        err=repr(e)
    return {'i':i,'q':q,'ok':bool(ans) and not err,'err':err,'ttfb':ttfb,'total':round(time.time()-t0,2),'chunks':chunks,'len':len(ans),'start':t0,'answer':ans[:160]}
n=int(sys.argv[1]); out=sys.argv[2]
T0=time.time()
with ThreadPoolExecutor(n) as ex: res=list(ex.map(ask, range(n)))
T1=time.time()
for r in res: r['start']=round(r['start']-T0,2)
json.dump({'n':n,'wall':round(T1-T0,2),'results':res}, open(out,'w'), indent=1, ensure_ascii=False)
ok=[r for r in res if r['ok']]
print('n',n,'ok',len(ok),'wall',round(T1-T0,2))
for r in res: print(r['i'], r['ok'], 'ttfb',r['ttfb'],'total',r['total'],'chunks',r['chunks'], r['err'], '|', r['answer'][:70].replace('\n',' '))
