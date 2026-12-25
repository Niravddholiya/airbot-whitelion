p='groq_lb.py'
s=open(p).read()
def rep(a,b):
    global s
    assert a in s, a
    s=s.replace(a,b,1)
rep('''    def _relay(self, resp, model, stream):''','''    def _relay(self, resp, model, stream, stats=None):
        stats = stats if stats is not None else {}
        tail = b""''')
rep('''                    if not chunk:
                        break
                    self.wfile.write''','''                    if not chunk:
                        break
                    tail = (tail + chunk)[-40000:]
                        self.wfile.write''')
rep('''            except (BrokenPipeError, ConnectionResetError):
                pass
        else:
            data = resp.read()''','''            except (BrokenPipeError, ConnectionResetError):
                pass
            _summarize(tail, stats)
        else:
            data = resp.read()
            _summarize(data, stats)''')
rep('''            self._relay(resp, model, stream)''','''            stats = {}
            self._relay(resp, model, stream, stats)''')
rep('''"attempts": attempts, "secs": round(time.time() - t0, 2)})
            return''','''"attempts": attempts, "secs": round(time.time() - t0, 2), "out": stats})
            return''')
rep('''def log(rec):''','''def _summarize(buf, stats):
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


def log(rec):''')
open(p,'w').write(s)
