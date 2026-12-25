import sys, json, copy
sys.path.insert(0,'/workspace/airqube-bot')
from dify_client import call, login
print('login', login()[0])
mc=json.load(open('/workspace/airqube-bot/groq-lb/model_config.before.json'))
new=copy.deepcopy(mc)
new['model']['completion_params']['max_tokens']=1200
s,t=call('POST','/console/api/apps/bd4a8e95-818c-4786-8386-520e861d3a9a/model-config', new)
print('post', s, t[:200])
s,t=call('GET','/console/api/apps/bd4a8e95-818c-4786-8386-520e861d3a9a')
after=json.loads(t)['model_config']
json.dump(after, open('/workspace/airqube-bot/groq-lb/model_config.after.json','w'), indent=1, ensure_ascii=False)
print('model after', json.dumps(after['model']))
diffs=[k for k in set(mc)|set(after) if k not in ('model','updated_at','updated_by','created_at','created_by') and mc.get(k)!=after.get(k)]
print('other changed keys:', diffs)
print('prompt unchanged:', mc.get('pre_prompt')==after.get('pre_prompt'), 'datasets unchanged:', mc.get('dataset_configs')==after.get('dataset_configs'))
