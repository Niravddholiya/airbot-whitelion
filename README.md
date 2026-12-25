# AirBot by Whitelion

Exhibition and team chatbot for the Whitelion brand and the AirQube range, live at https://airbot.whitelion.in.

## What runs where
Everything runs on one DigitalOcean droplet (2 vCPU, 4 GB RAM + 4 GB swap, Bangalore).

| Part | Folder here | On the server |
|---|---|---|
| Public chat page (`/`) with voice, chat history, start form | `web/` | `/var/www/airbot` |
| Login, access panel (`/admin`), My bots (`/portal`), invite links (`/join/<code>`) | `access/` | `/opt/wl-access` (systemd `wl-access`) |
| Groq load-balancer (rotates gpt-oss-120b, gpt-oss-20b, qwen3.8-27b) | `groq-lb/groq_lb.py` | `/opt/groq-lb` (systemd `groq-lb`, 172.18.0.1:8787) |
| Dify 1.21.0 (bot engine, knowledge base, admin console at `/signin`) | not in repo (official Docker Compose install, see `deploy-plan.md`) | Docker containers |
| Caddy (HTTPS + routes; keeps the Dify app key server-side) | `deploy/Caddyfile` | `/etc/caddy` |
| Knowledge base (Markdown uploaded to Dify) | `kb/` | Dify dataset |
| Bot instructions | `system-prompt.md` | Dify app prompt |

## Secrets
No keys or passwords are in this repo. Copy `deploy/*.env.example`, fill the values, and keep them `chmod 600`:
- `/etc/caddy/airbot.env` (Dify app API key)
- `/etc/wl-access/env` (session secret, ZeptoMail, MSG91, Microsoft/Google OAuth)

## Deploy an update
```bash
scp -r web/* root@SERVER:/var/www/airbot/
scp -r access/app.py access/assets root@SERVER:/opt/wl-access/ && ssh root@SERVER systemctl restart wl-access
scp groq-lb/groq_lb.py root@SERVER:/opt/groq-lb/ && ssh root@SERVER systemctl restart groq-lb
scp deploy/Caddyfile root@SERVER:/etc/caddy/Caddyfile && ssh root@SERVER systemctl reload caddy
```
Back up first: `/root/airbot-backups/<name>-<date>/` (Caddyfile, env files, web root, `/opt/wl-access` data).

## Fresh server setup
See `deploy-plan.md` (swap, Docker, Dify install, Caddy, firewall 22/80/443).

## Sign-in methods
Email code (ZeptoMail) and mobile code (MSG91 DLT template) are on. Microsoft 365 and Google need their OAuth redirect URIs registered:
- `https://airbot.whitelion.in/auth/microsoft/callback`
- `https://airbot.whitelion.in/auth/google/callback`
