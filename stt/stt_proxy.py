#!/usr/bin/env python3
"""AirBot speech-to-text proxy.

Receives the WAV recorded by the AirBot page (POST /stt, multipart: file, language, user),
forwards it to Groq whisper-large-v3 with an optional language hint (en/hi/gu) and a prompt
of Whitelion product names, and returns {"text": ..., "language": ...}.
The Groq key stays on the server (GROQ_API_KEY in the environment).
"""
import io, json, os, re, sys, time, uuid, threading
from collections import defaultdict, deque
from email.parser import BytesParser
from email.policy import HTTP
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import urllib.request, urllib.error

GROQ_URL = os.environ.get("GROQ_STT_URL", "https://api.groq.com/openai/v1/audio/transcriptions")
GROQ_KEY = os.environ.get("GROQ_API_KEY", "")
MODEL = os.environ.get("STT_MODEL", "whisper-large-v3")
BIND = os.environ.get("BIND", "127.0.0.1")
PORT = int(os.environ.get("PORT", "8791"))
MAX_BYTES = 6 * 1024 * 1024
RATE_LIMIT = int(os.environ.get("STT_RATE_PER_MIN", "20"))  # per client IP per minute
PROMPT = os.environ.get("STT_PROMPT",
    "Whitelion AirQube. AirQube Q04, Q08, Q04 Pro, Z04, Z08, Z10, G1, G1 Pro, Q91, Q92, "
    "Zigbee, Wi-Fi, BLE, AirHome Pro, AirLock, AirSensor, KNX.")
LANGS = {"en", "hi", "gu"}
# Gujarati spoken words that Whisper writes in Devanagari when it mistakes Gujarati for Hindi.
GU_MARKERS = re.compile(r"(छे|છે|केटला|केटलो|केटली|शुं|अथवा|वगर|तमार|अमारा|करवु|जोईए|माटे|केवी|केवु)")
BN_RANGE = re.compile(r"[\u0980-\u09FF]")

_hits = defaultdict(deque)
_lock = threading.Lock()



# Visitors often say or type Whitelion as "White Lion", "White Line", "Whitelioen", "Whiteleon" etc.
# Normalise every close phonetic variant (Latin, Devanagari, Gujarati) to "Whitelion".
_WL_LATIN = re.compile(
    r"(?<![A-Za-z])(?:white|whit|whyt|wite)[\s.\-_]*"
    r"(?:li(?:on|ons|ne|nes|oen|en|an|yn|n|ns)|le(?:on|ons|oen|an|en)|ly(?:on|ons|n)|loi(?:n|en)|leo)"
    r"(?![A-Za-z])",
    re.IGNORECASE)
_WL_DEVA = re.compile(
    r"(?:\u0935\u094d\u0939\u093e\u0907\u091f|\u0935\u094d\u0939\u093e\u0908\u091f|\u0935\u093e\u0907\u091f|\u0935\u093e\u0908\u091f|\u0939\u094d\u0935\u093e\u0907\u091f|\u0939\u094d\u0935\u093e\u0908\u091f)[\s.\-]*"
    "(?:\u0932\u093e\u0907\u0928|\u0932\u093e\u0908\u0928|\u0932\u093e\u092f\u0928|\u0932\u093f\u092f\u0928|\u0932\u093f\u092f\u094b\u0928|\u0932\u0940\u092f\u0928|\u0932\u093f\u0928|\u0932\u0949\u092f\u0928|\u0932\u093f\u092f\u0949\u0928|\u0932\u093e\u092f\u094b\u0928|\u0932\u093e\u090f\u0928)")
_WL_GUJA = re.compile(
    r"(?:\u0ab5\u0acd\u0ab9\u0abe\u0a88\u0a9f|\u0ab5\u0acd\u0ab9\u0abe\u0a87\u0a9f|\u0ab5\u0abe\u0a88\u0a9f|\u0ab5\u0abe\u0a87\u0a9f|\u0ab9\u0acd\u0ab5\u0abe\u0a88\u0a9f|\u0ab9\u0acd\u0ab5\u0abe\u0a87\u0a9f)[\s.\-]*"
    "(?:\u0ab2\u0abe\u0a88\u0aa8|\u0ab2\u0abe\u0a87\u0aa8|\u0ab2\u0abe\u0aaf\u0aa8|\u0ab2\u0ac0\u0aaf\u0aa8|\u0ab2\u0abf\u0aaf\u0aa8|\u0ab2\u0abf\u0a93\u0aa8|\u0ab2\u0ac0\u0a93\u0aa8|\u0ab2\u0abf\u0aa8|\u0ab2\u0abe\u0aaf\u0acb\u0aa8|\u0ab2\u0ac0\u0aaf\u0acb\u0aa8)")


def normalise_whitelion(text):
    if not text:
        return text
    for rx in (_WL_LATIN, _WL_DEVA, _WL_GUJA):
        text = rx.sub("Whitelion", text)
    return text


def log(*a):
    print(time.strftime("%Y-%m-%d %H:%M:%S"), *a, file=sys.stderr, flush=True)


def rate_ok(ip):
    now = time.time()
    with _lock:
        dq = _hits[ip]
        while dq and now - dq[0] > 60:
            dq.popleft()
        if len(dq) >= RATE_LIMIT:
            return False
        dq.append(now)
        if len(_hits) > 5000:
            for k in [k for k, v in _hits.items() if not v or now - v[-1] > 120]:
                _hits.pop(k, None)
        return True


def parse_multipart(ctype, body):
    msg = BytesParser(policy=HTTP).parsebytes(
        b"Content-Type: " + ctype.encode("latin-1") + b"\r\nMIME-Version: 1.0\r\n\r\n" + body)
    fields, files = {}, {}
    if not msg.is_multipart():
        return fields, files
    for part in msg.iter_parts():
        name = part.get_param("name", header="content-disposition")
        fn = part.get_filename()
        payload = part.get_payload(decode=True) or b""
        if fn is not None:
            files[name] = (fn, part.get_content_type(), payload)
        elif name:
            fields[name] = payload.decode("utf-8", "replace").strip()
    return fields, files


def build_multipart(fields, fname, fdata, fctype):
    b = "----airbot" + uuid.uuid4().hex
    out = io.BytesIO()
    for k, v in fields.items():
        out.write(("--%s\r\nContent-Disposition: form-data; name=\"%s\"\r\n\r\n%s\r\n" % (b, k, v)).encode("utf-8"))
    out.write(("--%s\r\nContent-Disposition: form-data; name=\"file\"; filename=\"%s\"\r\nContent-Type: %s\r\n\r\n" % (b, fname, fctype)).encode("utf-8"))
    out.write(fdata)
    out.write(("\r\n--%s--\r\n" % b).encode("utf-8"))
    return out.getvalue(), "multipart/form-data; boundary=" + b


def groq(fdata, fname, fctype, language=None):
    fields = {"model": MODEL, "response_format": "verbose_json", "temperature": "0", "prompt": PROMPT}
    if language:
        fields["language"] = language
    body, ct = build_multipart(fields, fname, fdata, fctype)
    last = None
    for attempt in range(2):
        req = urllib.request.Request(GROQ_URL, data=body, method="POST", headers={
            "Authorization": "Bearer " + GROQ_KEY, "Content-Type": ct, "User-Agent": "airbot-stt/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=45) as r:
                return r.status, json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            txt = e.read().decode("utf-8", "replace")[:300]
            last = (e.code, {"error": txt})
            if e.code == 429 and attempt == 0:
                time.sleep(2)
                continue
            return last
        except Exception as e:  # network error
            last = (502, {"error": str(e)[:200]})
            if attempt == 0:
                time.sleep(1)
                continue
    return last


def transcribe(fdata, fname, fctype, lang):
    """Returns (status, dict)."""
    if lang in LANGS:
        st, j = groq(fdata, fname, fctype, lang)
        if st != 200:
            return st, j
        return 200, {"text": (j.get("text") or "").strip(), "language": lang, "detected": j.get("language")}
    # Auto: let Whisper detect, then re-run as Gujarati if it looks like Gujarati written in another script.
    st, j = groq(fdata, fname, fctype, None)
    if st != 200:
        return st, j
    text = (j.get("text") or "").strip()
    det = str(j.get("language") or "")
    dl = det.lower()
    rerun = False
    if dl in ("gujarati", "gu"):
        code = "gu"
    elif dl in ("english", "en"):
        code = "en"
    elif dl in ("hindi", "hi"):
        code = "hi"
    else:
        code = dl
    if code != "gu" and (dl in ("bengali", "bn") or BN_RANGE.search(text) or (code == "hi" and GU_MARKERS.search(text))):
        st2, j2 = groq(fdata, fname, fctype, "gu")
        if st2 == 200 and (j2.get("text") or "").strip():
            text = j2["text"].strip()
            code = "gu"
            rerun = True
    return 200, {"text": normalise_whitelion(text), "language": code, "detected": det, "rerun_gu": rerun}


class H(BaseHTTPRequestHandler):
    server_version = "airbot-stt"
    sys_version = ""

    def log_message(self, fmt, *args):
        pass

    def _send(self, status, obj):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path.split("?")[0] in ("/stt/health", "/health"):
            return self._send(200, {"ok": True, "model": MODEL, "key": bool(GROQ_KEY)})
        return self._send(404, {"error": "not found"})

    def do_POST(self):
        if self.path.split("?")[0] != "/stt":
            return self._send(404, {"error": "not found"})
        ip = self.headers.get("X-Real-IP") or self.headers.get("X-Forwarded-For", "").split(",")[0].strip() or self.client_address[0]
        if not rate_ok(ip):
            return self._send(429, {"error": "rate_limited", "message": "Too many voice requests. Please wait a moment."})
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = 0
        if n <= 0 or n > MAX_BYTES:
            return self._send(413, {"error": "bad_size", "message": "Audio is empty or too long."})
        ctype = self.headers.get("Content-Type", "")
        if "multipart/form-data" not in ctype:
            return self._send(400, {"error": "bad_request"})
        body = self.rfile.read(n)
        try:
            fields, files = parse_multipart(ctype, body)
        except Exception:
            return self._send(400, {"error": "bad_multipart"})
        f = files.get("file")
        if not f or len(f[2]) < 1000:
            return self._send(400, {"error": "no_audio", "message": "No audio received."})
        lang = (fields.get("language") or "auto").lower()
        if lang not in LANGS:
            lang = "auto"
        fname = re.sub(r"[^A-Za-z0-9._-]", "", f[0] or "") or "voice.wav"
        fctype = f[1] if f[1] and f[1].startswith("audio/") else "audio/wav"
        t0 = time.time()
        st, res = transcribe(f[2], fname, fctype, lang)
        if st != 200:
            log("stt error", st, lang, len(f[2]), str(res)[:200])
            code = 429 if st == 429 else 502
            return self._send(code, {"error": "stt_failed", "message": "Voice recognition failed."})
        log("stt ok", "lang=%s" % lang, "detected=%s" % res.get("detected"), "out=%s" % res.get("language"),
            "rerun=%s" % res.get("rerun_gu", False), "bytes=%d" % len(f[2]), "%.2fs" % (time.time() - t0))
        return self._send(200, {"text": res["text"], "language": res["language"]})


if __name__ == "__main__":
    if not GROQ_KEY:
        log("WARNING: GROQ_API_KEY not set")
    srv = ThreadingHTTPServer((BIND, PORT), H)
    log("airbot-stt listening on %s:%d model=%s" % (BIND, PORT, MODEL))
    srv.serve_forever()
