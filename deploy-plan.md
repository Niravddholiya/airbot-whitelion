# Deployment plan: AirQube Assistant on self-hosted Dify

Status: prepared, NOT deployed. No server has been created and nothing has been spent.
Waiting for Nirav's approval of the server, and for the subdomain DNS record.

Target: Ubuntu 24.04 droplet, 4 GB RAM, DigitalOcean BLR1 (Bangalore).
Domain: a subdomain such as `airqube.whitelion.in` (Nirav sets the DNS).
Stack: Dify (Docker Compose) + Caddy (automatic HTTPS) + Groq as the model provider.

## 0. Findings that change the plan

1. **Groq no longer serves Llama on this key.** A live check on 25 Dec 2026 with the box's GROQ_API_KEY:
   - `llama-3.3-70b-versatile` and `llama-3.1-8b-instant` return "model_not_found". Groq's deprecation notice lists the Llama 3.3 70B shutdown as 16 Aug 2026 for free/developer tiers.
   - Models the key can use now: `openai/gpt-oss-120b`, `openai/gpt-oss-20b`, `qwen/qwen3.8-27b`, plus guard/whisper/TTS models.
   - `openai/gpt-oss-120b` and `qwen/qwen3.8-27b` both answered a test prompt correctly.
   - Recommendation: `openai/gpt-oss-120b` (Groq's own recommended replacement), with `qwen/qwen3.8-27b` as the fallback. Nirav should confirm he is fine with a non-Llama Groq model.
2. **Groq has no embeddings API** (`/openai/v1/embeddings` returns 404). For the knowledge base, use Dify's **Economical** index, which uses keyword search and needs no embedding model. The knowledge base is small (12 short Markdown files), so keyword retrieval is adequate. If semantic search is wanted later, add an embedding provider (for example a local embedding plugin or another API key).
3. **4 GB is Dify's official minimum, and it is tight.** Official requirement: CPU >= 2 cores, RAM >= 4 GiB, Docker Compose >= 2.35.0 (for `.env` precedence). Independent measurements (Dec 2026) show Dify using about 3.4 GiB idle across about 15 containers. So: add 4 GB swap, and consider an 8 GB droplet if budget allows.
4. **Current Dify release: 1.21.0** (latest on GitHub, checked 25 Dec 2026). Default compose profiles: `weaviate,postgresql,collaboration`.

## 1. Server (after approval only)

- Create the droplet: Ubuntu 24.04 LTS, BLR1, 2 vCPU / 4 GB (or 8 GB), SSH key login.
- Add a DNS **A record**: `airqube.whitelion.in` → droplet public IP. Wait for it to resolve (`dig +short airqube.whitelion.in`).

## 2. Base setup on the server

```bash
sudo apt update && sudo apt -y upgrade
# 4 GB swap
sudo fallocate -l 4G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile && sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
# Docker Engine + Compose plugin (official Docker apt repo)
curl -fsSL https://get.docker.com | sudo sh
docker compose version   # must be >= 2.35.0
# Firewall
sudo ufw allow OpenSSH && sudo ufw allow 80 && sudo ufw allow 443 && sudo ufw --force enable
```

## 3. Install Dify

```bash
git clone --branch 1.21.0 --depth 1 https://github.com/langgenius/dify.git
cd dify/docker
cp .env.example .env
openssl rand -hex 32      # paste into DIFY_AGENT_LOCAL_SANDBOX_AUTH_TOKEN
```

Edit `.env`:
- `COMPOSE_PROFILES=weaviate,postgresql,collaboration` (default).
- Move Dify's own nginx off ports 80/443 so Caddy can use them:
  - `EXPOSE_NGINX_PORT=127.0.0.1:8080` — if this form is rejected, use `8080` and rely on the firewall; verify with `docker compose ps`.
  - `EXPOSE_NGINX_SSL_PORT=8443`
- Public URLs:
  - `CONSOLE_WEB_URL=https://airqube.whitelion.in`
  - `CONSOLE_API_URL=https://airqube.whitelion.in`
  - `SERVICE_API_URL=https://airqube.whitelion.in`
  - `APP_WEB_URL=https://airqube.whitelion.in`
  - `FILES_URL=https://airqube.whitelion.in`
- Replace the default secrets before exposing it: `DB_PASSWORD`, `REDIS_PASSWORD`, and the sandbox/plugin keys (see Dify docs "Secure the Deployment").

Start:
```bash
docker compose up -d
docker compose ps --all     # long-running services Up/healthy; init_permissions Exited (0)
free -h                     # check memory headroom
```

## 4. Caddy for HTTPS

```bash
sudo apt -y install debian-keyring debian-archive-keyring apt-transport-https curl
curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' | sudo gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' | sudo tee /etc/apt/sources.list.d/caddy-stable.list
sudo apt update && sudo apt -y install caddy
```

`/etc/caddy/Caddyfile`:
```
airqube.whitelion.in {
    encode gzip
    reverse_proxy 127.0.0.1:8080
}
```
```bash
sudo systemctl reload caddy
```
Caddy gets and renews the Let's Encrypt certificate automatically once DNS points to the droplet.

Optional: restrict the admin console (`/apps`, `/datasets`, `/plugins`, `/signin` etc.) to office IPs with Caddy matchers, and leave `/chat/*`, `/chatbot/*`, `/api/*`, `/_next/*` public. Simpler alternative: keep a strong admin password and disable public sign-up.

Then open `https://airqube.whitelion.in/install` and create the admin account.

## 5. Groq as model provider

Dify uses model providers as Marketplace plugins. Two options:

**A. Official Groq plugin** (Marketplace → search "Groq", by langgenius). Enter the Groq API key. Caveat: the plugin's bundled model list still names the retired Llama models, and Groq plugin credential validation calls `openai/gpt-oss-20b`. If `openai/gpt-oss-120b` is not selectable, use option B.

**B. "OpenAI-API-compatible" plugin** (Marketplace, langgenius) — recommended, because the model ID is typed in manually:
- Model type: LLM
- Model name: `openai/gpt-oss-120b`
- API key: the Groq API key
- API endpoint URL: `https://api.groq.com/openai/v1`
- Completion mode: Chat
Then set it as the default system reasoning model (Settings → Model Provider).

Never paste the key into chat logs or files that get shared.

## 6. Knowledge base

1. Knowledge → Create Knowledge → upload the 12 files from `/workspace/airqube-bot/kb/` (copy them to the server with `scp`).
2. Chunk settings: General, delimiter `\n\n`, max chunk length about 800–1000 characters (keeps each product's FAQ together).
3. Index method: **Economical** (no embedding model needed; see section 0).
4. Name it "AirQube Knowledge". Check retrieval with the built-in retrieval test, e.g. "Q08 relays", "neutral wire", "warranty".

## 7. Create the chatbot app

1. Studio → Create from blank → **Chatbot**, name "AirQube Assistant by Whitelion".
2. Model: Groq `openai/gpt-oss-120b`, temperature 0.2, max tokens ~400.
3. Context: add "AirQube Knowledge". Retrieval: top-k 4–6.
4. Paste the system prompt from `system-prompt.md`.
5. Features: Conversation opener = welcome message; add the 6 suggested questions.
6. Run the test questions in `system-prompt.md` in the Debug/Preview panel, then Publish.

## 8. Share link and embed

- **Share link** (for the QR code at the booth): in the app's **Access Point / Publish → Web App**, copy the public URL, of the form `https://airqube.whitelion.in/chat/<app-token>`. Generate the QR code from this URL.
- **Embed on a website**: Publish → Embed (or Access Point → Embed Into Site) gives the token.
  - Iframe: `<iframe src="https://airqube.whitelion.in/chatbot/<app-token>" width="100%" height="600" frameborder="0"></iframe>`
  - Chat bubble: add the `window.difyChatbotConfig = { token: '<app-token>', baseUrl: 'https://airqube.whitelion.in' }` script plus Dify's `embed.min.js` before `</body>`.
- Kiosk/booth tablet: open the share link full-screen in the browser.

## 9. After the exhibition

- Take a backup (`dify/docker/volumes`), then destroy the droplet to stop charges, or keep it if Nirav wants to reuse it.
- Rotate the Groq key if it was shared widely.

## Open items for Nirav
- Approve creating the server (cost), and 4 GB vs 8 GB.
- Confirm the subdomain (e.g. `airqube.whitelion.in`) and add the DNS A record.
- Approve using Groq `openai/gpt-oss-120b` instead of Llama.
