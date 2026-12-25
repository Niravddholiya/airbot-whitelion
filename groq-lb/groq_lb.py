#!/usr/bin/env python3
"""Tiny OpenAI-compatible proxy that spreads Groq chat requests across free models.

Dify's OpenAI-API-compatible provider for openai/gpt-oss-120b points here.
Each request starts on the next model in round-robin order. If that model
returns 429 (rate limit), 5xx, 404, or cannot be reached, the request is
retried on the next model before any bytes are sent back to Dify.
If every model returns 429, the proxy waits for the soonest reset and tries
again, within WAIT_BUDGET seconds, instead of failing straight away.
Streaming responses are passed through unchanged.
"""
import http.client
import json
import os
import re
import ssl
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

UPSTREAM = os.environ.get("GROQ_UPSTREAM", "https://api.groq.com")
MODELS = [m.strip() for m in os.environ.get(
    "GROQ_MODELS", "openai/gpt-oss-120b,openai/gpt-oss-20b,qwen/qwen3.8-27b").split(",") if m.strip()]
BIND = os.environ.get("BIND", "172.18.0.1")
PORT = int(os.environ.get("PORT", "8787"))
TIMEOUT = float(os.environ.get("UPSTREAM_TIMEOUT", "90"))
RETRY_STATUSES = {404, 408, 429, 500, 502, 503, 504}
WAIT_BUDGET = float(os.environ.get("WAIT_BUDGET", "20"))
MAX_WAIT = float(os.environ.get("MAX_WAIT", "10"))
LOG = os.environ.get("LOG_FILE", "/var/log/groq-lb/requests.log")

_lock = threading.Lock()
_rr = 0
_cooldown = {m: 0.0 for m in MODELS}
_stats = {m: {"ok": 0, "fail": 0} for m in MODELS}
_up = urlsplit(UPSTREAM)
_ctx = ssl.create_default_context()


def _summarize(buf, stats):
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



def log(rec):
    rec["t"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    line = json.dumps(rec)
    try:
        with _lock:
            with open(LOG, "a") as f:
                f.write(line + "\n")
    except Exception:
        pass
    print(line, file=sys.stderr, flush=True)


def order_for_request():
    global _rr
    with _lock:
        start = _rr % len(MODELS)
        _rr += 1
        now = time.time()
        rot = [MODELS[(start + i) % len(MODELS)] for i in range(len(MODELS))]
        ready = [m for m in rot if _cooldown[m] <= now]
        cooling = sorted([m for m in rot if _cooldown[m] > now], key=lambda m: _cooldown[m])
        return ready + cooling


def connect():
    if _up.scheme == "https":
        return http.client.HTTPSConnection(_up.hostname, _up.port or 443, timeout=TIMEOUT, context=_ctx)
    return http.client.HTTPConnection(_up.hostname, _up.port or 80, timeout=TIMEOUT)


def retry_after(resp, body=b""):
    m = re.search(rb"try again in (?:(\d+)m)?([\d.]+)(ms|s)", body or b"")
    if m:
        secs = float(m.group(2)) / (1000.0 if m.group(3) == b"ms" else 1.0)
        if m.group(1):
            secs += 60 * int(m.group(1))
        return max(0.2, min(secs, 60.0))
    v = resp.getheader("retry-after")
    try:
        return max(0.2, min(float(v), 60.0))
    except (TypeError, ValueError):
        return 5.0


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "groq-lb"

    def log_message(self, fmt, *args):
        pass

    def _send(self, status, body, ctype="application/json"):
        if isinstance(body, str):
            body = body.encode()
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        p = urlsplit(self.path).path
        if p in ("/health", "/v1/health"):
            with _lock:
                st = {m: dict(_stats[m], cooling=_cooldown[m] > time.time()) for m in MODELS}
            return self._send(200, json.dumps({"ok": True, "models": st}))
        if p.rstrip("/").endswith("/models"):
            data = [{"id": m, "object": "model", "owned_by": "groq"} for m in MODELS]
            return self._send(200, json.dumps({"object": "list", "data": data}))
        return self._send(404, json.dumps({"error": {"message": "not found"}}))

    def do_POST(self):
        p = urlsplit(self.path).path
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n) if n else b""
        if not p.rstrip("/").endswith("/chat/completions"):
            return self._passthrough(raw)
        try:
            body = json.loads(raw or b"{}")
        except Exception:
            return self._send(400, json.dumps({"error": {"message": "invalid json"}}))
        stream = bool(body.get("stream"))
        t0 = time.time()
        attempts = []
        last = None
        waited = 0.0
        while True:
            waits = []
            n429 = 0
            for model in order_for_request():
                body["model"] = model
                payload = json.dumps(body).encode()
                try:
                    conn = connect()
                    headers = {
                        "Authorization": self.headers.get("Authorization", ""),
                        "Content-Type": "application/json",
                        "Accept": self.headers.get("Accept", "*/*"),
                        "User-Agent": "airbot-groq-lb/1.0",
                    }
                    conn.request("POST", "/openai/v1/chat/completions", body=payload, headers=headers)
                    resp = conn.getresponse()
                except Exception as e:
                    attempts.append({"model": model, "error": type(e).__name__})
                    last = (502, json.dumps({"error": {"message": "upstream connection error"}}).encode(), "application/json")
                    continue
                if resp.status in RETRY_STATUSES:
                    data = resp.read()
                    conn.close()
                    if resp.status == 429:
                        n429 += 1
                        ra = retry_after(resp, data)
                        waits.append(ra)
                        with _lock:
                            _cooldown[model] = time.time() + ra
                    with _lock:
                        _stats[model]["fail"] += 1
                    attempts.append({"model": model, "status": resp.status})
                    last = (resp.status, data, resp.getheader("Content-Type") or "application/json")
                    continue
                with _lock:
                    _stats[model]["ok" if resp.status == 200 else "fail"] += 1
                attempts.append({"model": model, "status": resp.status})
                stats = {}
                self._relay(resp, model, stream, stats)
                conn.close()
                log({"path": p, "stream": stream, "served_by": model, "status": resp.status,
                     "attempts": attempts, "secs": round(time.time() - t0, 2), "out": stats})
                return
            if n429 == len(MODELS) and waits:
                w = min(min(waits) + 0.15, MAX_WAIT)
                if waited + w <= WAIT_BUDGET:
                    attempts.append({"wait": round(w, 2)})
                    time.sleep(w)
                    waited += w
                    continue
            break
        status, data, ctype = last or (503, b'{"error":{"message":"no models"}}', "application/json")
        self._send(status, data, ctype)
        log({"path": p, "stream": stream, "served_by": None, "status": status,
             "attempts": attempts, "secs": round(time.time() - t0, 2)})

    def _relay(self, resp, model, stream, stats=None):
        stats = stats if stats is not None else {}
        tail = b""
        self.send_response(resp.status)
        ctype = resp.getheader("Content-Type") or "application/json"
        self.send_header("Content-Type", ctype)
        self.send_header("X-Groq-LB-Model", model)
        if stream and resp.status == 200:
            self.send_header("Transfer-Encoding", "chunked")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            try:
                while True:
                    chunk = resp.read1(4096) if hasattr(resp, "read1") else resp.read(4096)
                    if not chunk:
                        break
                    tail = (tail + chunk)[-40000:]
                    self.wfile.write(b"%x\r\n" % len(chunk) + chunk + b"\r\n")
                    self.wfile.flush()
                self.wfile.write(b"0\r\n\r\n")
                self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError):
                pass
            _summarize(tail, stats)
        else:
            data = resp.read()
            _summarize(data, stats)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    def _passthrough(self, raw):
        try:
            conn = connect()
            conn.request("POST", "/openai/v1" + urlsplit(self.path).path.replace("/v1", "", 1), body=raw, headers={
                "Authorization": self.headers.get("Authorization", ""),
                "Content-Type": self.headers.get("Content-Type", "application/json")})
            resp = conn.getresponse()
            data = resp.read()
            self._send(resp.status, data, resp.getheader("Content-Type") or "application/json")
            conn.close()
        except Exception:
            self._send(502, json.dumps({"error": {"message": "upstream connection error"}}))


if __name__ == "__main__":
    srv = ThreadingHTTPServer((BIND, PORT), H)
    srv.daemon_threads = True
    print(f"groq-lb listening on {BIND}:{PORT}, models={MODELS}", file=sys.stderr, flush=True)
    srv.serve_forever()
