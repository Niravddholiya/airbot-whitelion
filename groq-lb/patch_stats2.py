p='groq_lb.py'
L=open(p).read().split('\n')
def find(prefix, start=0):
    for i in range(start,len(L)):
        if L[i].strip()==prefix: return i
    raise Exception(prefix)
i=find('def _relay(self, resp, model, stream):')
L[i]='    def _relay(self, resp, model, stream, stats=None):'
L[i+1:i+1]=['        stats = stats if stats is not None else {}','        tail = b""']
i=find('if not chunk:')
assert L[i+1].strip()=='break'
ind=L[i][:len(L[i])-len(L[i].lstrip())]
L.insert(i+2, ind+'tail = (tail + chunk)[-40000:]')
i=find('except (BrokenPipeError, ConnectionResetError):')
assert L[i+1].strip()=='pass' and L[i+2].strip()=='else:' and L[i+3].strip()=='data = resp.read()'
ind=L[i+1][:len(L[i+1])-len(L[i+1].lstrip())]
L.insert(i+4, ind+'_summarize(data, stats)')
L.insert(i+2, ind+'_summarize(tail, stats)')
i=find('self._relay(resp, model, stream)')
ind=L[i][:len(L[i])-len(L[i].lstrip())]
L[i]=ind+'stats = {}'
L.insert(i+1, ind+'self._relay(resp, model, stream, stats)')
i=find('"attempts": attempts, "secs": round(time.time() - t0, 2)})', find('stats = {}'))
L[i]=L[i].replace('"secs": round(time.time() - t0, 2)})','"secs": round(time.time() - t0, 2), "out": stats})')
i=find('def log(rec):')
fn='''def _summarize(buf, stats):
    """Record output sizes and finish reason only (no text)."""
    content = reasoning = 0
    finish = None
    text = buf.decode("utf-8", "replace")
    objs = []
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("data:"):
            line = line[5:].strip()
        if not line or line == "[DONE]":
            continue
        try:
            objs.append(json.loads(line))
        except Exception:
            pass
    if not objs and text.strip().startswith("{"):
        try:
            objs.append(json.loads(text))
        except Exception:
            pass
    for o in objs:
        for ch in o.get("choices") or []:
            d = ch.get("delta") or ch.get("message") or {}
            content += len(d.get("content") or "")
            reasoning += len(d.get("reasoning") or d.get("reasoning_content") or "")
            if ch.get("finish_reason"):
                finish = ch.get("finish_reason")
    stats.update({"content_chars": content, "reasoning_chars": reasoning, "finish": finish})


'''
L[i:i]=fn.split('\n')
open(p,'w').write('\n'.join(L))
