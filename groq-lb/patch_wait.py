p='groq_lb.py'
s=open(p).read()
s=s.replace('''RETRY_STATUSES = {404, 408, 429, 500, 502, 503, 504}''','''RETRY_STATUSES = {404, 408, 429, 500, 502, 503, 504}
# If every model answers 429, wait for the soonest reset (Groq says e.g. "try again in 367ms")
# and go round again, within this total budget, instead of failing straight away.
WAIT_BUDGET = float(os.environ.get("WAIT_BUDGET", "20"))
MAX_WAIT = float(os.environ.get("MAX_WAIT", "10"))''')
s=s.replace('''def retry_after(resp):''','''def retry_after(resp, body=b""):
    import re
    m = re.search(rb"try again in (?:(\\d+)m)?([\\d.]+)(ms|s)", body or b"")
    if m:
        secs = float(m.group(2)) / (1000.0 if m.group(3) == b"ms" else 1.0) + (60 * int(m.group(1)) if m.group(1) else 0)
        return max(0.2, min(secs, 60.0))
    return retry_after_header(resp)


def retry_after_header(resp):''')
s=s.replace('''        attempts = []
        last = None
        for model in order_for_request():''','''        attempts = []
        last = None
        waited = 0.0
        while True:
          waits = []
          n429 = 0
          for model in order_for_request():''')
start=s.index('          for model in order_for_request():')
end=s.index('        status, data, ctype = last or')
body=s[start:end]
lines=body.split('\n')
new=[]
for i,l in enumerate(lines):
    if i==0: new.append(l); continue
    new.append(('  '+l) if l.strip() else l)
body='\n'.join(new)
old='''                if resp.status == 429:
                    with _lock:
                        _cooldown[model] = time.time() + retry_after(resp)'''
assert old in body, 'cooldown block not found'
body=body.replace(old,'''                if resp.status == 429:
                    n429 += 1
                    ra = retry_after(resp, data)
                    waits.append(ra)
                    with _lock:
                        _cooldown[model] = time.time() + ra''')
body=body.rstrip('\n')+'''
          if n429 == len(MODELS) and waits:
              w = min(min(waits) + 0.15, MAX_WAIT)
              if waited + w <= WAIT_BUDGET:
                  attempts.append({"wait": round(w, 2)})
                  time.sleep(w)
                  waited += w
                  continue
          break
'''
s=s[:start]+body+s[end:]
open(p,'w').write(s)
