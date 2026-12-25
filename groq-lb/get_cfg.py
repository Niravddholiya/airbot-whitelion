import sys, json
sys.path.insert(0,'/workspace/airqube-bot')
from dify_client import call, login
print('login', login()[0])
s,t=call('GET','/console/api/apps/bd4a8e95-818c-4786-8386-520e861d3a9a')
print('get', s)
d=json.loads(t)
mc=d.get('model_config')
json.dump(mc, open('/workspace/airqube-bot/groq-lb/model_config.before.json','w'), indent=1, ensure_ascii=False)
print(json.dumps(mc.get('model'), ensure_ascii=False))
print(sorted(mc.keys()))
