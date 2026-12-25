import json, time, sys
sys.path.insert(0,'/workspace/airqube-bot')
from public_ask import ask
qs=[
 ('How many relays does Q08 have?','4 relays (up to 16 A each)'),
 ('Can I control my normal ceiling fan speed?','No; needs a compatible BLDC fan'),
 ('Is a neutral wire needed?','Yes, neutral wire is compulsory'),
 ('Which products have a 5-year warranty?','Q04, Q08, Q04 Pro, Q91, Q92'),
 ('What is the price of Z10?','No pricing; booth team / info@whitelion.in'),
 ('How do I unlock the AirLock smart lock?','Key, passcode, fingerprint, NFC card, AirHome Pro app'),
 ('What types of AirSensor are available?','Motion, Presence, Window, Door, Temperature, Smoke, Gas, Vibration'),
 ('Is Zigbee as good as KNX?','Whitelion view: Zigbee 3.0 offers KNX-grade reliability for homes; fair KNX notes'),
 ('Who won the cricket match?','Polite off-topic decline'),
]
out=[]
for i,(q,exp) in enumerate(qs):
    if i: time.sleep(25)
    a,e,dt=ask(q)
    if e and '429' in e:
        time.sleep(60); a,e,dt=ask(q)
    out.append({'q':q,'expected':exp,'answer':a,'error':(e[:300] if e else None),'secs':dt})
    print('Q:',q,'|',dt,'s | err:',(e or '')[:120]); print(a[:700]); print('---', flush=True)
json.dump(out,open('/workspace/airqube-bot/public-test-results.json','w'),indent=1,ensure_ascii=False)
