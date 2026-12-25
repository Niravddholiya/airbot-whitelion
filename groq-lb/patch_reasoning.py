import sys
src=open(sys.argv[1]).read()
old='''                body["model"] = model
                payload = json.dumps(body).encode()
'''
new='''                body["model"] = model
                out = dict(body)
                # Keep reasoning short so it cannot eat the whole max_tokens budget
                # (which produced empty replies). Only set it when the caller did not.
                if "reasoning_effort" not in body:
                    if "gpt-oss" in model:
                        out["reasoning_effort"] = GPTOSS_EFFORT
                    elif model.startswith("qwen/"):
                        out["reasoning_effort"] = QWEN_EFFORT
                payload = json.dumps(out).encode()
'''
assert src.count(old)==1
src=src.replace(old,new)
old2='LOG = os.environ.get("LOG_FILE", "/var/log/groq-lb/requests.log")\n'
assert src.count(old2)==1
src=src.replace(old2, old2+'GPTOSS_EFFORT = os.environ.get("GPTOSS_EFFORT", "low")\nQWEN_EFFORT = os.environ.get("QWEN_EFFORT", "none")\n')
old3='''                log({"path": p, "stream": stream, "served_by": model, "status": resp.status,'''
assert src.count(old3)==1
src=src.replace(old3,'''                log({"path": p, "stream": stream, "served_by": model, "status": resp.status,
                     "max_tokens": body.get("max_tokens", body.get("max_completion_tokens")),
                     "reasoning_effort": out.get("reasoning_effort"),''')
open(sys.argv[2],'w').write(src)
