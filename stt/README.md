# airbot-stt: speech-to-text proxy with language hint

`POST /stt` (multipart: `file` = WAV from the chat page, `language` = auto|en|hi|gu) forwards the audio to
Groq `whisper-large-v3` with the language hint and a prompt of Whitelion product names, and returns
`{"text": ..., "language": ...}`. In `auto` mode, if Whisper detects Bengali, or Hindi with Gujarati marker words
(છે/छे, કેટલા/केटला, અથવા/अथवा, વગર/वगर ...), it re-runs once with `language=gu`.

The Groq key stays on the server in `/etc/airbot-stt/env` (`GROQ_API_KEY=...`, chmod 600).

Deploy:

```
install -d /opt/airbot-stt /etc/airbot-stt
cp stt/stt_proxy.py /opt/airbot-stt/
cp stt/airbot-stt.service /etc/systemd/system/
systemctl daemon-reload && systemctl enable --now airbot-stt
```

Caddy routes `/stt` to `127.0.0.1:8791` (see deploy/Caddyfile). Limit: 20 requests per IP per minute, 6 MB max.

`voice-tests/` holds the before/after transcription results for the Hindi, Gujarati and English test clips.
