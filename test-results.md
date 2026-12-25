# AirBot by Whitelion: test results (25 Dec 2026, IST)

## Setup
- Droplet 633546312 "airqube-exhibition-bot", IP 168.144.119.9, blr1, s-2vcpu-4gb. Firewall allows only 22/80/443.
- Dify 1.21.0 on localhost. Caddy on 80/443.
- Custom frontend at / (files in /var/www/airbot). It calls the Dify Service API through /api-proxy/*, where Caddy adds the app API key on the server. The key is not in the browser JS.
- Dify fallback page: /chat/mcpRx1Nrj13UHUgf (still shows Dify branding, as the licence requires).

## DNS / TLS
- airbot.whitelion.in returns NXDOMAIN on Cloudflare and Google DNS. The A record (host airbot, value 168.144.119.9) has not been added.
- No certificate yet. Let's Encrypt and ZeroSSL failed with "DNS problem: NXDOMAIN". https://airbot.whitelion.in does not work yet.
- Consequence: the mic cannot record on http://168.144.119.9 because browsers only allow microphone access on HTTPS. On HTTP, tapping the mic shows "Voice needs the secure link: https://airbot.whitelion.in".

## Custom frontend tests (390x844 mobile, headless Chrome)
| Question | Result |
|---|---|
| What is the warranty on AirQube products? | OK. 5-year: Q04, Q08, Q04 Pro, Q91, Q92. 1-year: Z04, Z08, Z10, G1, G1 Pro, Air Remote, Knob |
| Is a neutral wire required for AirQube installation? | OK. "Yes, a neutral wire is compulsory for any AirQube installation." |
| How can I unlock the AirLock smart lock? | OK. Key, passcode, fingerprint, NFC card, AirHome Pro app. No invented details this time |
| Is Zigbee as good as KNX? | OK. Whitelion's view, fair to KNX for large commercial projects |
| AirQube क्या है और Q08 में कितने रिले होते हैं? | OK. Answered in Hindi: AirQube explained, Q08 has 4 relays up to 16 A |
| Voice (fake mic playing the Hindi gTTS clip, secure-context override) | Transcribed and answered in Hindi, but the fake device looped the clip, so the transcript was garbled ("Q क्या है और Q8 ..."). The bot said it had no relay count for Q08. Direct upload of the same WAV through /api-proxy/audio-to-text transcribed correctly |

Other checks:
- Start form: an invalid phone (12345) is rejected. +91, spaces and a leading 0 are accepted and stored as 10 digits.
- Leads: name and phone are stored on each message (e.g. {"name": "Priya Shah", "phone": "9876543210"}).
- User messages show the initials avatar (ND, PS). New chat resets to the welcome message and chips.
- Mic states: idle is brown with a white ring and brass halo. Recording is red with a pulsing ring and "Listening… tap to stop". Transcribing shows a spinner and "Converting your voice to text…".
- Contrast: all checked text is 5.4:1 or better (WCAG AA needs 4.5:1). White on mic brown is 6.99:1, white on recording red is 5.44:1.
- No JS errors in the browser.

## Limits (Groq free tier)
- openai/gpt-oss-120b, openai/gpt-oss-20b and qwen/qwen3.8-27b: 8,000 tokens/min each, 100 requests. Load balancing across the three roughly triples throughput.
- whisper-large-v3 (default STT) and whisper-large-v3-turbo: 100 requests per window, no token limit reported.

## QR
- qr.png encodes https://airbot.whitelion.in/ (verified by decoding).
