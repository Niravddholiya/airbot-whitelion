#!/usr/bin/env python3
"""Whitelion bot access service.

Sign-in (email OTP, mobile OTP, Microsoft 365, Google), people / groups / bots / invite links,
admin panel (/admin), user portal (/portal) and a session-checked proxy for private Dify bots (/bot-api/<slug>/...).
Python standard library only + SQLite, so it stays small on the shared 4 GB server.
"""
import base64, calendar, hashlib, hmac, html, http.client, json, os, re, secrets, smtplib, sqlite3, ssl, sys, threading, time
import urllib.error, urllib.parse, urllib.request
from email.message import EmailMessage
from email.utils import formataddr
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

E = os.environ.get
DB_PATH = E('WL_DB', '/var/lib/wl-access/access.db')
LISTEN = E('WL_LISTEN', '127.0.0.1:8790')
ADMIN_EMAILS = {x.strip().lower() for x in E('ADMIN_EMAILS', 'nirav@whitelion.in').split(',') if x.strip()}
SECRET = (E('SESSION_SECRET') or secrets.token_hex(32)).encode()
DIFY_BASE = E('DIFY_API_BASE', 'http://127.0.0.1:8080/v1').rstrip('/')
WEB_ROOT = E('AIRBOT_WEB_ROOT', '/var/www/airbot')
ASSETS = E('WL_ASSETS', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'assets'))
OAUTH_ORIGIN = E('OAUTH_ORIGIN', 'https://airbot.whitelion.in').rstrip('/')
OTP_TTL = int(E('OTP_TTL_SECONDS', '300'))
OTP_MAX_ATTEMPTS = 5
SESSION_DAYS = int(E('SESSION_DAYS', '30'))
TEST_SINK = E('OTP_TEST_SINK', '')  # test mode only: codes for *@test.invalid are written here instead of being sent
IST = 19800

ZEPTO_PASS = E('ZEPTO_SMTP_PASSWORD', '')
ZEPTO_HOST = E('ZEPTO_SMTP_HOST', 'smtp.zeptomail.in')
ZEPTO_PORT = int(E('ZEPTO_SMTP_PORT', '587'))
ZEPTO_USER = E('ZEPTO_SMTP_USER', 'emailapikey')
ZEPTO_API = E('ZEPTO_API_URL', 'https://api.zeptomail.in/v1.1/email')
MAIL_FROM = E('MAIL_FROM', 'noreply@whitelion.in')
MAIL_FROM_NAME = E('MAIL_FROM_NAME', 'Whitelion')
MSG91_KEY = E('MSG91_AUTH_KEY', '')
MSG91_TEMPLATE = E('MSG91_OTP_TEMPLATE_ID', '')
SMS_ON = E('SMS_OTP_ENABLED', '0') == '1' and bool(MSG91_KEY and MSG91_TEMPLATE)
EMAIL_ON = bool(ZEPTO_PASS)
MS_TENANT, MS_CLIENT, MS_SECRET = E('ENTRA_TENANT_ID', ''), E('ENTRA_CLIENT_ID', ''), E('ENTRA_CLIENT_SECRET', '')
MS_ON = E('MS_LOGIN_ENABLED', '0') == '1' and bool(MS_TENANT and MS_CLIENT and MS_SECRET)
G_CLIENT, G_SECRET = E('GOOGLE_CLIENT_ID', ''), E('GOOGLE_CLIENT_SECRET', '')
G_ON = E('GOOGLE_LOGIN_ENABLED', '0') == '1' and bool(G_CLIENT and G_SECRET)

SEED_GROUPS = ['Staff', 'R&D', 'Channel Partner', 'Electrician', 'Architect']

def now(): return int(time.time())
def log(*a): print(*a, file=sys.stderr, flush=True)
def esc(s): return html.escape('' if s is None else str(s), quote=True)
def ist_date(ts, with_time=False):
    if not ts: return ''
    t = time.gmtime(int(ts) + IST)
    return time.strftime('%d %b %Y, %H:%M IST' if with_time else '%d %b %Y', t)

# ---------------------------------------------------------------- database
_local = threading.local()
WLOCK = threading.RLock()

def db():
    c = getattr(_local, 'c', None)
    if c is None:
        c = sqlite3.connect(DB_PATH, timeout=10, isolation_level=None, check_same_thread=False)
        c.row_factory = sqlite3.Row
        c.execute('pragma foreign_keys=on'); c.execute('pragma busy_timeout=5000')
        _local.c = c
    return c

def q(sql, args=()): return [dict(r) for r in db().execute(sql, args).fetchall()]
def one(sql, args=()):
    r = db().execute(sql, args).fetchone()
    return dict(r) if r else None
def ex(sql, args=()):
    with WLOCK:
        cur = db().execute(sql, args)
        return cur.lastrowid

SCHEMA = '''
create table if not exists people(id integer primary key, name text not null default '', email text unique, mobile text unique,
  method text default '', status text not null default 'active', is_admin integer not null default 0, created_at integer,
  last_login integer, invite_id integer, note text default '');
create table if not exists groups_(id integer primary key, name text unique not null, description text default '', created_at integer);
create table if not exists memberships(person_id integer not null references people(id) on delete cascade,
  group_id integer not null references groups_(id) on delete cascade, status text not null default 'active', added_at integer, via text,
  primary key(person_id, group_id));
create table if not exists bots(id integer primary key, slug text unique not null, name text not null, description text default '',
  dify_app_id text default '', api_key text default '', visibility text not null default 'private', enabled integer not null default 1,
  public_url text default '', starters text default '[]', intro text default '', created_at integer);
create table if not exists bot_groups(bot_id integer not null references bots(id) on delete cascade,
  group_id integer not null references groups_(id) on delete cascade, primary key(bot_id, group_id));
create table if not exists invites(id integer primary key, token text unique not null, group_id integer not null references groups_(id) on delete cascade,
  label text default '', expires_at integer not null, max_uses integer, uses integer not null default 0, auto_approve integer not null default 1,
  revoked integer not null default 0, created_at integer, created_by integer);
create table if not exists otps(id integer primary key, channel text, target text, code_hash text, expires_at integer, attempts integer default 0, created_at integer);
create table if not exists sessions(token_hash text primary key, person_id integer not null references people(id) on delete cascade,
  created_at integer, expires_at integer, ip text, ua text);
create table if not exists audit(id integer primary key, ts integer, actor text, action text, detail text);
'''

def init_db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    with WLOCK:
        db().executescript(SCHEMA)
        db().execute('pragma journal_mode=wal')
        for g in SEED_GROUPS:
            db().execute('insert or ignore into groups_(name, created_at) values(?,?)', (g, now()))
        if not one("select id from bots where slug='airbot'"):
            db().execute('''insert into bots(slug,name,description,dify_app_id,api_key,visibility,enabled,public_url,created_at)
              values('airbot','AirBot by Whitelion','Public exhibition bot for Whitelion and AirQube. Anyone can use it without signing in.',?,?, 'public',1,'/',?)''',
              (E('AIRBOT_DIFY_APP_ID', ''), E('AIRBOT_API_KEY', ''), now()))
        elif E('AIRBOT_API_KEY'):
            db().execute("update bots set api_key=? where slug='airbot' and api_key=''", (E('AIRBOT_API_KEY'),))
        for em in ADMIN_EMAILS:
            if not one('select id from people where email=?', (em,)):
                db().execute("insert into people(name,email,method,status,is_admin,created_at) values(?,?,?,?,1,?)",
                             ('Nirav Dholiya' if em == 'nirav@whitelion.in' else em.split('@')[0], em, 'seed', 'active', now()))
                pid = one('select id from people where email=?', (em,))['id']
                st = one("select id from groups_ where name='Staff'")
                if st: db().execute("insert or ignore into memberships values(?,?,?,?,?)", (pid, st['id'], 'active', now(), 'seed'))

def audit(actor, action, detail=''):
    try: ex('insert into audit(ts,actor,action,detail) values(?,?,?,?)', (now(), actor, action, str(detail)[:500]))
    except Exception as e: log('audit fail', e)

# ---------------------------------------------------------------- helpers
_rl, _rl_lock = {}, threading.Lock()
def rate_ok(key, limit, window):
    t = time.time()
    with _rl_lock:
        arr = [x for x in _rl.get(key, []) if x > t - window]
        ok = len(arr) < limit
        if ok: arr.append(t)
        _rl[key] = arr
        if len(_rl) > 20000:
            for k in list(_rl)[:10000]: _rl.pop(k, None)
        return ok

EMAIL_RE = re.compile(r'^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$')
def norm_email(v):
    v = (v or '').strip().lower()
    return v if EMAIL_RE.match(v) and len(v) <= 120 else None
def norm_mobile(v):
    s = re.sub(r'[\s()\-]', '', v or '')
    if s.startswith('+91'): s = s[3:]
    elif s.startswith('0091'): s = s[4:]
    elif re.fullmatch(r'91\d{10}', s): s = s[2:]
    elif re.fullmatch(r'0\d{10}', s): s = s[1:]
    return '91' + s if re.fullmatch(r'[6-9]\d{9}', s) else None
def mask(target):
    if '@' in target:
        a, b = target.split('@', 1); return a[:2] + '***@' + b
    return target[:2] + '******' + target[-3:]
def sha(s): return hashlib.sha256(s.encode()).hexdigest()
def sign(data):
    raw = base64.urlsafe_b64encode(json.dumps(data, separators=(',', ':')).encode()).decode().rstrip('=')
    sig = hmac.new(SECRET, raw.encode(), 'sha256').hexdigest()[:32]
    return raw + '.' + sig
def unsign(val):
    try:
        raw, sig = val.rsplit('.', 1)
        if not hmac.compare_digest(sig, hmac.new(SECRET, raw.encode(), 'sha256').hexdigest()[:32]): return None
        d = json.loads(base64.urlsafe_b64decode(raw + '=' * (-len(raw) % 4)))
        return d if d.get('exp', 0) > now() else None
    except Exception: return None
def safe_next(n):
    n = n or '/portal'
    return n if n.startswith('/') and not n.startswith('//') and '\\' not in n else '/portal'
def initials(name):
    parts = [p for p in re.split(r'\s+', (name or '').strip()) if p]
    if not parts: return '?'
    return (parts[0][0] + (parts[-1][0] if len(parts) > 1 else '')).upper()

# ---------------------------------------------------------------- invites / people
def invite_state(inv):
    if not inv: return 'missing'
    if inv['revoked']: return 'revoked'
    if inv['expires_at'] < now(): return 'expired'
    if inv['max_uses'] and inv['uses'] >= inv['max_uses']: return 'full'
    return 'active'
def get_invite(token):
    if not token or not re.fullmatch(r'[A-Za-z0-9_\-]{10,64}', token): return None
    return one('select i.*, g.name group_name from invites i join groups_ g on g.id=i.group_id where token=?', (token,))
def valid_invite(token):
    inv = get_invite(token)
    return inv if invite_state(inv) == 'active' else None

def is_admin(p): return bool(p and (p.get('is_admin') or (p.get('email') or '') in ADMIN_EMAILS))

def join_group(p, inv, method):
    with WLOCK:
        m = one('select * from memberships where person_id=? and group_id=?', (p['id'], inv['group_id']))
        if m and m['status'] == 'active': return
        status = 'active' if (inv['auto_approve'] or is_admin(p)) else 'pending'
        if m: ex('update memberships set status=?, via=? where person_id=? and group_id=?', (status, 'invite:%d' % inv['id'], p['id'], inv['group_id']))
        else:
            ex('insert into memberships values(?,?,?,?,?)', (p['id'], inv['group_id'], status, now(), 'invite:%d' % inv['id']))
            ex('update invites set uses=uses+1 where id=?', (inv['id'],))
        audit(p.get('email') or p.get('mobile'), 'joined_group', '%s via invite %d (%s, %s)' % (inv['group_name'], inv['id'], status, method))

def resolve_person(email, mobile, name, method, invite_token):
    """Returns (person, error). Creates the person only when they come through a valid invite (or are an admin)."""
    with WLOCK:
        p = one('select * from people where email=?', (email,)) if email else one('select * from people where mobile=?', (mobile,))
        inv = valid_invite(invite_token) if invite_token else None
        admin_id = bool(email and email in ADMIN_EMAILS)
        if invite_token and not inv and not p:
            return None, 'This invite link has expired, was revoked or is full. Please ask Whitelion for a new link.'
        if p:
            if p['status'] == 'removed' and not admin_id:
                return None, 'Your access has been removed. Please contact Whitelion if this is a mistake.'
            if name and not p['name']: ex('update people set name=? where id=?', (name, p['id']))
            ex('update people set last_login=?, method=? where id=?', (now(), method, p['id']))
            p = one('select * from people where id=?', (p['id'],))
            if inv: join_group(p, inv, method)
            return p, None
        if not inv and not admin_id:
            return None, "This email or number isn't registered yet. Please open the invite link Whitelion shared with you, or ask your Whitelion contact for one."
        if not name:
            if email and not inv: name = email.split('@')[0].replace('.', ' ').title()
            else: return None, 'need_name'
        status = 'active' if (admin_id or inv['auto_approve']) else 'pending'
        pid = ex('insert into people(name,email,mobile,method,status,is_admin,created_at,last_login,invite_id) values(?,?,?,?,?,?,?,?,?)',
                 (name[:60], email, mobile, method, status, 1 if admin_id else 0, now(), now(), inv['id'] if inv else None))
        p = one('select * from people where id=?', (pid,))
        audit(email or mobile, 'signed_up', '%s via %s (%s)' % (name, method, status))
        if inv: join_group(p, inv, method)
        return p, None

def allowed_bots(p):
    if is_admin(p):
        return q('select * from bots where enabled=1 order by visibility desc, name')
    if p and p['status'] == 'active':
        return q('''select distinct b.* from bots b where b.enabled=1 and (b.visibility='public' or b.id in (
            select bg.bot_id from bot_groups bg join memberships m on m.group_id=bg.group_id where m.person_id=? and m.status='active'))
            order by b.visibility desc, b.name''', (p['id'],))
    return q("select * from bots where enabled=1 and visibility='public' order by name")

def can_use(p, bot):
    if not bot or not bot['enabled']: return False
    if bot['visibility'] == 'public': return True
    return any(b['id'] == bot['id'] for b in allowed_bots(p)) if p else False

# ---------------------------------------------------------------- OTP delivery
def otp_hash(channel, target, code): return hmac.new(SECRET, ('%s|%s|%s' % (channel, target, code)).encode(), 'sha256').hexdigest()

def send_email_otp(to, code):
    subject = '%s is your Whitelion sign-in code' % code
    text = 'Your Whitelion sign-in code is %s.\nIt expires in %d minutes. If you did not ask for it, ignore this email.\n\nWhitelion Systems' % (code, OTP_TTL // 60)
    body = ('<div style="font-family:Arial,sans-serif;background:#F5F0E8;padding:24px"><div style="max-width:420px;margin:auto;background:#fff;border:1px solid #DED3C5;border-radius:14px;padding:24px;color:#222321">'
            '<p style="margin:0 0 6px;font-size:13px;color:#75513F;letter-spacing:.08em;text-transform:uppercase">Whitelion</p>'
            '<h2 style="margin:0 0 12px;font-family:Georgia,serif">Your sign-in code</h2>'
            '<p style="font-size:32px;font-weight:700;letter-spacing:.3em;margin:8px 0 16px;color:#75513F">%s</p>'
            '<p style="font-size:14px;line-height:1.5">It expires in %d minutes. If you did not ask for this code, you can ignore this email.</p></div></div>') % (code, OTP_TTL // 60)
    if TEST_SINK and to.endswith('@test.invalid'):
        with open(TEST_SINK, 'a') as f: f.write('%d email %s %s\n' % (now(), to, code))
        return True
    try:  # ZeptoMail HTTPS API (the SMTP password is the same send-mail token)
        payload = json.dumps({'from': {'address': MAIL_FROM, 'name': MAIL_FROM_NAME}, 'to': [{'email_address': {'address': to}}],
                              'subject': subject, 'htmlbody': body, 'textbody': text}).encode()
        tok = ZEPTO_PASS if ZEPTO_PASS.lower().startswith('zoho-enczapikey') else 'Zoho-enczapikey ' + ZEPTO_PASS
        req = urllib.request.Request(ZEPTO_API, data=payload, method='POST', headers={'Authorization': tok, 'Content-Type': 'application/json', 'Accept': 'application/json'})
        with urllib.request.urlopen(req, timeout=15) as r:
            if 200 <= r.status < 300:
                log('[otp:email] sent via api to', mask(to)); return True
    except Exception as e:
        log('[otp:email] api failed (%s), trying smtp' % type(e).__name__)
    try:
        msg = EmailMessage(); msg['From'] = formataddr((MAIL_FROM_NAME, MAIL_FROM)); msg['To'] = to; msg['Subject'] = subject
        msg.set_content(text); msg.add_alternative(body, subtype='html')
        with smtplib.SMTP(ZEPTO_HOST, ZEPTO_PORT, timeout=15) as s:
            s.starttls(context=ssl.create_default_context()); s.login(ZEPTO_USER, ZEPTO_PASS); s.send_message(msg)
        log('[otp:email] sent via smtp to', mask(to)); return True
    except Exception as e:
        log('[otp:email] smtp failed:', type(e).__name__, str(e)[:120]); return False

def send_sms_otp(mobile, code):
    if TEST_SINK and mobile.startswith('9100000'):
        with open(TEST_SINK, 'a') as f: f.write('%d sms %s %s\n' % (now(), mobile, code))
        return True
    try:
        qs = urllib.parse.urlencode({'template_id': MSG91_TEMPLATE, 'mobile': mobile, 'otp': code, 'otp_expiry': max(1, OTP_TTL // 60)})
        req = urllib.request.Request('https://control.msg91.com/api/v5/otp?' + qs, data=b'{}', method='POST',
                                     headers={'authkey': MSG91_KEY, 'Content-Type': 'application/json', 'Accept': 'application/json'})
        with urllib.request.urlopen(req, timeout=15) as r:
            d = json.loads(r.read() or b'{}')
        ok = d.get('type') == 'success'
        log('[otp:sms]', 'sent' if ok else 'rejected', mask(mobile), '' if ok else str(d.get('message'))[:120])
        return ok
    except Exception as e:
        log('[otp:sms] failed:', type(e).__name__); return False

# ---------------------------------------------------------------- OAuth
def http_json(url, data=None, headers=None):
    body = urllib.parse.urlencode(data).encode() if data is not None else None
    req = urllib.request.Request(url, data=body, headers=dict({'Accept': 'application/json'}, **(headers or {})))
    try:
        with urllib.request.urlopen(req, timeout=15) as r: return json.loads(r.read())
    except urllib.error.HTTPError as e:
        try: return json.loads(e.read())
        except Exception: return {'error': 'http_%d' % e.code}

def jwt_claims(tok):
    p = tok.split('.')[1]
    return json.loads(base64.urlsafe_b64decode(p + '=' * (-len(p) % 4)))

PROVIDERS = {
    'microsoft': lambda: {'on': MS_ON, 'client': MS_CLIENT, 'secret': MS_SECRET,
        'auth': 'https://login.microsoftonline.com/%s/oauth2/v2.0/authorize' % MS_TENANT,
        'token': 'https://login.microsoftonline.com/%s/oauth2/v2.0/token' % MS_TENANT, 'scope': 'openid profile email'},
    'google': lambda: {'on': G_ON, 'client': G_CLIENT, 'secret': G_SECRET, 'auth': 'https://accounts.google.com/o/oauth2/v2/auth',
        'token': 'https://oauth2.googleapis.com/token', 'scope': 'openid email profile'},
}

# ---------------------------------------------------------------- pages
def asset(name):
    with open(os.path.join(ASSETS, name), 'rb') as f: return f.read()

def page(title, body, extra_head='', body_class=''):
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">'
            '<meta name="theme-color" content="#222321"><title>%s</title><link rel="icon" href="/logo.png">'
            '<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
            '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Manrope:wght@400;500;600;700;800&family=Fraunces:wght@600;700&display=swap">'
            '<link rel="stylesheet" href="/auth/assets/access.css?v=5">%s</head><body class="%s">%s</body></html>') % (esc(title), extra_head, body_class, body)

def topbar(p, title, links=''):
    who = ''
    if p:
        who = '<span class="av" title="%s">%s</span>' % (esc(p['name']), esc(initials(p['name'])))
    return ('<header class="top"><a class="brand" href="/portal"><img src="/logo.png" alt="Whitelion"><span>%s</span></a>'
            '<nav class="top-nav">%s%s<a class="lnk" href="/auth/logout">Sign out</a></nav></header>') % (esc(title), links, who)

def methods_cfg(is_https):
    return {'email': EMAIL_ON, 'sms': SMS_ON, 'microsoft': MS_ON, 'google': G_ON, 'oauth_origin': OAUTH_ORIGIN}

def login_page(next_url, invite=None, error=None, is_https=False):
    inv_html = ''
    if invite:
        inv_html = ('<div class="invite-banner"><span class="tag">Invitation</span><strong>Join %s</strong>'
                    '<span>Sign in to get access to the Whitelion bots for this team.%s</span></div>') % (
            esc(invite['group_name']), '' if invite['auto_approve'] else ' Whitelion will approve your access after you sign in.')
    cfg = methods_cfg(is_https)
    cfg.update({'next': next_url, 'invite': invite['token'] if invite else '', 'needName': bool(invite)})
    oauth = ''
    q_inv = ('&invite=' + urllib.parse.quote(invite['token'])) if invite else ''
    q_next = 'next=' + urllib.parse.quote(next_url)
    if MS_ON:
        oauth += ('<a class="btn-sso" href="%s/auth/microsoft/start?%s%s"><svg viewBox="0 0 21 21" aria-hidden="true"><rect x="1" y="1" width="9" height="9" fill="#f25022"/>'
                  '<rect x="11" y="1" width="9" height="9" fill="#7fba00"/><rect x="1" y="11" width="9" height="9" fill="#00a4ef"/><rect x="11" y="11" width="9" height="9" fill="#ffb900"/></svg>'
                  'Continue with Microsoft 365</a>') % (esc(OAUTH_ORIGIN), q_next, q_inv)
    if G_ON:
        oauth += ('<a class="btn-sso" href="%s/auth/google/start?%s%s"><svg viewBox="0 0 48 48" aria-hidden="true"><path fill="#EA4335" d="M24 9.5c3.5 0 6.6 1.2 9 3.6l6.7-6.7C35.6 2.4 30.2 0 24 0 14.6 0 6.6 5.4 2.6 13.3l7.8 6C12.3 13.6 17.7 9.5 24 9.5z"/>'
                  '<path fill="#4285F4" d="M46.1 24.5c0-1.6-.1-3.1-.4-4.5H24v9h12.4c-.5 2.9-2.2 5.3-4.6 6.9l7.4 5.7c4.3-4 6.9-9.9 6.9-17.1z"/><path fill="#FBBC05" d="M10.4 28.7c-.5-1.4-.8-3-.8-4.7s.3-3.3.8-4.7l-7.8-6C.9 16.6 0 20.2 0 24s.9 7.4 2.6 10.7l7.8-6z"/>'
                  '<path fill="#34A853" d="M24 48c6.5 0 11.9-2.1 15.9-5.8l-7.4-5.7c-2.1 1.4-4.8 2.3-8.5 2.3-6.3 0-11.7-4.1-13.6-9.8l-7.8 6C6.6 42.6 14.6 48 24 48z"/></svg>'
                  'Continue with Google</a>') % (esc(OAUTH_ORIGIN), q_next, q_inv)
    tabs = ''
    if EMAIL_ON and SMS_ON:
        tabs = '<div class="seg" role="tablist"><button type="button" class="on" data-ch="email" role="tab" aria-selected="true">Email</button><button type="button" data-ch="sms" role="tab" aria-selected="false">Mobile number</button></div>'
    first = 'email' if EMAIL_ON else ('sms' if SMS_ON else '')
    otp_form = ''
    if first:
        otp_form = '''<form id="otpForm" novalidate>%s
  <div id="nameRow" %s><label class="lbl" for="nameIn">Your full name</label><input id="nameIn" autocomplete="name" maxlength="60" placeholder="e.g. Priya Shah"></div>
  <div id="emailRow" %s><label class="lbl" for="emailIn">Email address</label><input id="emailIn" type="email" inputmode="email" autocomplete="email" maxlength="120" placeholder="you@example.com"></div>
  <div id="smsRow" %s><label class="lbl" for="mobileIn">Mobile number</label><div class="cc"><span>+91</span><input id="mobileIn" type="tel" inputmode="numeric" autocomplete="tel-national" maxlength="14" placeholder="10-digit mobile number"></div></div>
  <div id="codeRow" hidden><label class="lbl" for="codeIn">6-digit code</label><input id="codeIn" class="code" inputmode="numeric" autocomplete="one-time-code" maxlength="6" placeholder="••••••">
    <p class="hint" id="sentTo"></p></div>
  <p id="msg" class="msg" role="alert" hidden></p>
  <button id="goBtn" class="btn-primary" type="submit">Send code</button>
  <button id="resendBtn" class="btn-text" type="button" hidden>Resend code</button>
  <button id="changeBtn" class="btn-text" type="button" hidden>Use a different email or number</button>
</form>''' % (tabs, '' if invite else 'hidden', '' if first == 'email' else 'hidden', '' if first == 'sms' else 'hidden')
    sep = '<div class="or"><span>or</span></div>' if (otp_form and oauth) else ''
    err = '<p class="msg show" role="alert">%s</p>' % esc(error) if error else ''
    body = '''<main class="center"><div class="card login">
  <img class="logo" src="/logo.png" alt="Whitelion">
  <h1>Sign in</h1><p class="sub">Whitelion bots for our team and partners</p>
  %s%s%s%s<div class="sso">%s</div>
  <p class="fine">Visitors at the Whitelion booth can use <a href="/">AirBot</a> without signing in.</p>
</div></main>
<script>window.WL_LOGIN=%s;</script><script src="/auth/assets/login.js?v=3"></script>''' % (
        inv_html, err, otp_form, sep, oauth, json.dumps(cfg).replace('</', '<\\/'))
    return page('Sign in · Whitelion', body, body_class='bg')

def portal_page(p):
    bots = allowed_bots(p)
    pending = p['status'] == 'pending' or bool(one("select 1 from memberships where person_id=? and status='pending'", (p['id'],)))
    groups = q("select g.name, m.status from memberships m join groups_ g on g.id=m.group_id where m.person_id=? order by g.name", (p['id'],))
    cards = ''
    for b in bots:
        href = b['public_url'] if (b['visibility'] == 'public' and b['public_url']) else '/portal/chat/' + b['slug']
        cards += ('<a class="bot-card" href="%s"><span class="bot-ic">%s</span><span class="bot-txt"><strong>%s</strong><span>%s</span></span>'
                  '<span class="pill %s">%s</span></a>') % (esc(href), esc(initials(b['name'])), esc(b['name']), esc(b['description'] or ''),
                                                            'pub' if b['visibility'] == 'public' else 'priv', 'Public' if b['visibility'] == 'public' else 'Team')
    note = ''
    if pending:
        note = '<div class="note warn"><strong>Waiting for approval.</strong> Whitelion will approve your access soon. Your team bots will appear here after that.</div>'
    chips = ''.join('<span class="chip%s">%s%s</span>' % (' pend' if g['status'] == 'pending' else '', esc(g['name']), ' · pending' if g['status'] == 'pending' else '') for g in groups)
    links = '<a class="lnk" href="/admin">Access panel</a>' if is_admin(p) else ''
    body = '''%s<main class="wrap"><section class="hello"><h1>Hi %s</h1><p class="sub">These are the Whitelion bots you can use.</p>
<div class="chips">%s</div></section>%s<section class="bot-list">%s</section>%s</main>''' % (
        topbar(p, 'My bots', links), esc(p['name'].split(' ')[0] if p['name'] else ''), chips, note, cards or '<p class="empty">No bots yet.</p>', kb_section(p))
    return page('My bots · Whitelion', body)

def chat_js():
    with open(os.path.join(WEB_ROOT, 'app.js'), encoding='utf-8') as f: src = f.read()
    reps = [
        ("var API = '/api-proxy';", "var CFG = window.WL_BOT || {}; var API = CFG.api || '/api-proxy';"),
        ("var STORE_USER = 'wl_airbot_user_id';", "var STORE_USER = 'wl_airbot_user_id' + (CFG.slug ? '_' + CFG.slug : '');"),
        ("var STORE_LEAD = 'wl_airbot_lead';", "var STORE_LEAD = 'wl_airbot_lead' + (CFG.slug ? '_' + CFG.slug : '');"),
        ("var STARTERS = [", "var STARTERS = CFG.slug ? (CFG.starters || []) : ["),
        ("\"I'm AirBot by Whitelion.\"", "\"I'm \" + (CFG.name || 'AirBot by Whitelion') + \".\""),
        ("p2.textContent = '", "p2.textContent = CFG.intro || '"),
        ("state.lead = loadLead();", "state.lead = CFG.lead || loadLead();"),
        ("if (state.lead && state.lead.name && state.lead.phone)", "if (state.lead && state.lead.name && (state.lead.phone || CFG.lead))"),
    ]
    for a, b in reps:
        if a not in src: log('[chat.js] patch point missing:', a[:40])
        src = src.replace(a, b, 1)
    return src.encode()

def chat_page(p, bot):
    with open(os.path.join(WEB_ROOT, 'index.html'), encoding='utf-8') as f: h = f.read()
    try: starters = json.loads(bot['starters'] or '[]')
    except Exception: starters = []
    cfg = {'api': '/bot-api/' + bot['slug'], 'slug': bot['slug'], 'name': bot['name'], 'intro': bot['intro'] or bot['description'] or '',
           'starters': starters, 'lead': {'name': p['name'] or 'Team member', 'phone': (p['mobile'] or '')[-10:]}}
    cfg_js = '<script>window.WL_BOT=%s;</script>' % json.dumps(cfg).replace('</', '<\\/')
    h = h.replace('<script src="/app.js"></script>', cfg_js + '<script src="/portal/assets/chat.js?v=3"></script>')
    h = h.replace('<title>AirBot by Whitelion</title>', '<title>%s · Whitelion</title>' % esc(bot['name']))
    h = h.replace('<h1 class="hdr-title">AirBot by Whitelion</h1>', '<h1 class="hdr-title">%s</h1>' % esc(bot['name']))
    h = h.replace('<img class="hdr-logo" src="/logo.png" alt="Whitelion logo">',
                  '<a href="/portal" aria-label="Back to My bots" title="My bots" style="display:inline-flex;align-items:center;gap:6px;text-decoration:none;color:inherit">'
                  '<span aria-hidden="true" style="font-size:22px;line-height:1">&#8249;</span><img class="hdr-logo" src="/logo.png" alt="Whitelion logo"></a>')
    h = h.replace('placeholder="Ask about AirQube..."', 'placeholder="Type your question..."')
    h = h.replace('Chats from this device only.', 'Your chats with this bot.')
    return h

# ---------------------------------------------------------------- Dify proxy
PROXY_ROUTES = [('POST', r'chat-messages'), ('POST', r'chat-messages/[\w\-]+/stop'), ('GET', r'conversations'), ('DELETE', r'conversations/[\w\-]+'),
                ('POST', r'conversations/[\w\-]+/name'), ('GET', r'messages'), ('GET', r'messages/[\w\-]+/suggested'), ('POST', r'messages/[\w\-]+/feedbacks'),
                ('GET', r'parameters'), ('GET', r'meta'), ('GET', r'info'), ('POST', r'audio-to-text'), ('POST', r'text-to-audio')]
_dify = urllib.parse.urlsplit(DIFY_BASE)

# ---------------------------------------------------------------- handler
class H(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    server_version = 'wl-access'
    sys_version = ''

    def log_message(self, fmt, *args):
        log('%s %s %s' % (self.command, self.path.split('?')[0][:80], args[1] if len(args) > 1 else ''))

    def do_GET(self): self.route()
    def do_HEAD(self): self.route()
    def do_POST(self): self.route()
    def do_DELETE(self): self.route()

    # ---- basics
    def https(self): return self.headers.get('X-Forwarded-Proto', '') == 'https'
    def origin(self): return ('https' if self.https() else 'http') + '://' + (self.headers.get('Host') or '168.144.119.9')
    def ip(self): return (self.headers.get('X-Forwarded-For') or self.client_address[0]).split(',')[0].strip()
    def cookies(self):
        out = {}
        for part in (self.headers.get('Cookie') or '').split(';'):
            if '=' in part:
                k, v = part.split('=', 1); out[k.strip()] = v.strip()
        return out
    def cookie(self, name, val, max_age):
        parts = ['%s=%s' % (name, val), 'Path=/', 'HttpOnly', 'SameSite=Lax', 'Max-Age=%d' % max_age]
        if self.https(): parts.append('Secure')
        return ('Set-Cookie', '; '.join(parts))
    def send(self, code, body, ctype='text/html; charset=utf-8', headers=(), cache='no-store'):
        if isinstance(body, str): body = body.encode()
        self.send_response(code)
        self.send_header('Content-Type', ctype); self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', cache); self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'same-origin'); self.send_header('X-Frame-Options', 'SAMEORIGIN')
        for k, v in headers: self.send_header(k, v)
        self.end_headers()
        if self.command != 'HEAD': self.wfile.write(body)
    def json(self, code, obj, headers=()): self.send(code, json.dumps(obj), 'application/json', headers)
    def redirect(self, loc, headers=()):
        self.send_response(302); self.send_header('Location', loc); self.send_header('Content-Length', '0'); self.send_header('Cache-Control', 'no-store')
        for k, v in headers: self.send_header(k, v)
        self.end_headers()
    def body(self, limit=65536):
        raw = getattr(self, '_raw', b'')
        if len(raw) > limit: raise ValueError('too_large')
        return raw
    def jbody(self):
        try: return json.loads(self.body() or b'{}')
        except Exception: return {}
    def same_origin(self):
        o = self.headers.get('Origin')
        return (not o) or o == self.origin()

    # ---- session
    def session(self):
        tok = self.cookies().get('wl_sess')
        if not tok or len(tok) > 100: return None, None
        s = one('select * from sessions where token_hash=? and expires_at>?', (sha(tok), now()))
        if not s: return None, None
        p = one('select * from people where id=?', (s['person_id'],))
        if not p or (p['status'] == 'removed' and not is_admin(p)): return None, None
        return p, hmac.new(SECRET, ('csrf|' + tok).encode(), 'sha256').hexdigest()[:32]
    def start_session(self, p):
        tok = secrets.token_urlsafe(32)
        ex('delete from sessions where expires_at<?', (now(),))
        ex('insert into sessions values(?,?,?,?,?,?)', (sha(tok), p['id'], now(), now() + SESSION_DAYS * 86400, self.ip(), (self.headers.get('User-Agent') or '')[:200]))
        return self.cookie('wl_sess', tok, SESSION_DAYS * 86400)

    # ---- router
    def route(self):
        u = urllib.parse.urlsplit(self.path)
        path, self.qs = u.path, urllib.parse.parse_qs(u.query)
        m = self.command if self.command != 'HEAD' else 'GET'
        # always read the whole request body first, so an early reply never leaves bytes on a keep-alive connection
        self._raw = b''
        try: n = int(self.headers.get('Content-Length') or 0)
        except ValueError: n = -1
        if n < 0 or n > 16 * 1024 * 1024 or (self.headers.get('Transfer-Encoding') or '').lower() == 'chunked':
            self.close_connection = True
            return self.json(413 if n > 0 else 411, {'error': 'Request body not accepted.'}, [('Connection', 'close')])
        if n: self._raw = self.rfile.read(n)
        try:
            if path.startswith('/bot-api/'): return self.bot_proxy(path, u.query)
            if path.startswith('/auth/assets/') or path.startswith('/portal/assets/') or path.startswith('/admin/assets/'): return self.static(path)
            if path.startswith('/join/'): return self.join(path[6:])
            if path == '/auth/health': return self.json(200, {'ok': True})
            if path in ('/auth', '/auth/', '/auth/login'):
                p, _ = self.session()
                nxt = safe_next((self.qs.get('next') or ['/portal'])[0])
                if p: return self.redirect(nxt)
                return self.send(200, login_page(nxt, None, (self.qs.get('error') or [None])[0], self.https()))
            if path == '/auth/otp/send' and m == 'POST': return self.otp_send()
            if path == '/auth/otp/verify' and m == 'POST': return self.otp_verify()
            if path == '/auth/me':
                p, _ = self.session()
                return self.json(200, {'signedIn': bool(p), 'name': p['name'] if p else None, 'admin': is_admin(p)})
            if path == '/auth/logout':
                tok = self.cookies().get('wl_sess')
                if tok: ex('delete from sessions where token_hash=?', (sha(tok),))
                return self.redirect('/auth/login', [self.cookie('wl_sess', '', 0)])
            mm = re.fullmatch(r'/auth/(microsoft|google)/(start|callback)', path)
            if mm: return self.oauth(mm.group(1), mm.group(2))
            if path.startswith('/kb-api/'): return self.kb_api(path, m)
            if path in ('/portal/knowledge', '/portal/knowledge/'):
                p, _ = self.session()
                if not p: return self.redirect('/auth/login?next=/portal/knowledge')
                eb = editable_bots(p)
                if len(eb) == 1: return self.redirect('/portal/knowledge/' + eb[0]['slug'])
                return self.send(200, knowledge_index_page(p))
            mm = re.fullmatch(r'/portal/knowledge/([a-z0-9\-]{2,40})/?', path)
            if mm:
                p, csrf = self.session()
                if not p: return self.redirect('/auth/login?next=' + urllib.parse.quote(path))
                bot = one('select * from bots where slug=?', (mm.group(1),))
                if not bot or not is_editor(p, bot) or not bot_datasets(bot):
                    return self.send(403, page('No access', '<main class="center"><div class="card"><h1>No access</h1><p class="sub">You are not a knowledge editor for this bot. Ask Whitelion to add you.</p><a class="btn-primary" href="/portal">Back to My bots</a></div></main>', body_class='bg'))
                return self.send(200, knowledge_page(p, bot, csrf))
            if path in ('/portal', '/portal/'):
                p, _ = self.session()
                if not p: return self.redirect('/auth/login?next=/portal')
                return self.send(200, portal_page(p))
            mm = re.fullmatch(r'/portal/chat/([a-z0-9\-]{2,40})/?', path)
            if mm:
                p, _ = self.session()
                bot = one('select * from bots where slug=?', (mm.group(1),))
                if not p and not (bot and bot['visibility'] == 'public'): return self.redirect('/auth/login?next=' + urllib.parse.quote(path))
                if not can_use(p, bot): return self.send(403, page('No access', '<main class="center"><div class="card"><h1>No access</h1><p class="sub">You do not have access to this bot. Ask Whitelion to add you to the right team.</p><a class="btn-primary" href="/portal">Back to My bots</a></div></main>', body_class='bg'))
                return self.send(200, chat_page(p or {'name': 'Visitor', 'mobile': ''}, bot))
            if path == '/admin' or path == '/admin/' or path.startswith('/admin/api/'): return self.admin(path, m)
            return self.send(404, page('Not found', '<main class="center"><div class="card"><h1>Page not found</h1><a class="btn-primary" href="/portal">My bots</a></div></main>', body_class='bg'))
        except BrokenPipeError:
            pass
        except Exception as e:
            log('ERROR', path, type(e).__name__, str(e)[:300])
            try: self.json(500, {'error': 'Something went wrong. Please try again.'})
            except Exception: pass

    def static(self, path):
        name = path.rsplit('/', 1)[1]
        if path == '/portal/assets/chat.js': return self.send(200, chat_js(), 'application/javascript; charset=utf-8', cache='no-cache')
        types = {'css': 'text/css; charset=utf-8', 'js': 'application/javascript; charset=utf-8', 'svg': 'image/svg+xml', 'png': 'image/png'}
        ext = name.rsplit('.', 1)[-1]
        if not re.fullmatch(r'[a-z0-9\-]+\.(css|js|svg|png)', name): return self.send(404, 'not found', 'text/plain')
        try: return self.send(200, asset(name), types[ext], cache='public, max-age=300')
        except FileNotFoundError: return self.send(404, 'not found', 'text/plain')

    def join(self, token):
        inv = get_invite(token.strip('/'))
        st = invite_state(inv)
        if st != 'active':
            msg = {'missing': 'This invite link is not valid.', 'revoked': 'This invite link was turned off by Whitelion.',
                   'expired': 'This invite link has expired.', 'full': 'This invite link has reached its sign-up limit.'}[st]
            return self.send(410 if inv else 404, page('Invite link', '<main class="center"><div class="card login"><img class="logo" src="/logo.png" alt="Whitelion"><h1>Invite link</h1><p class="sub">%s Please ask your Whitelion contact for a new link.</p></div></main>' % esc(msg), body_class='bg'))
        p, _ = self.session()
        if p:  # already signed in: just add the group
            join_group(p, inv, 'invite-link')
            return self.redirect('/portal')
        return self.send(200, login_page('/portal', inv, None, self.https()))

    # ---- OTP
    def otp_send(self):
        if not self.same_origin(): return self.json(403, {'error': 'Bad origin'})
        d = self.jbody(); ch = d.get('channel'); ip = self.ip()
        if ch == 'email' and EMAIL_ON: target = norm_email(d.get('target'))
        elif ch == 'sms' and SMS_ON: target = norm_mobile(d.get('target'))
        else: return self.json(400, {'error': 'This sign-in method is not available.'})
        if not target: return self.json(400, {'error': 'Please enter a valid email address.' if ch == 'email' else 'Please enter a valid 10-digit Indian mobile number.'})
        if not rate_ok('ip-send:' + ip, 10, 900) or not rate_ok('t-send:' + target, 3, 600) or not rate_ok('t-day:' + target, 10, 86400):
            return self.json(429, {'error': 'Too many codes requested. Please wait a few minutes and try again.'})
        inv = d.get('invite') or ''
        exists = one('select id, status from people where %s=?' % ('email' if ch == 'email' else 'mobile'), (target,))
        if not exists and not valid_invite(inv) and not (ch == 'email' and target in ADMIN_EMAILS):
            return self.json(403, {'error': "This email or number isn't registered yet. Please open the invite link Whitelion shared with you."})
        if exists and exists['status'] == 'removed' and target not in ADMIN_EMAILS:
            return self.json(403, {'error': 'Your access has been removed. Please contact Whitelion if this is a mistake.'})
        code = '%06d' % secrets.randbelow(1000000)
        ex('delete from otps where channel=? and target=?', (ch, target))
        ex('delete from otps where expires_at<?', (now() - 3600,))
        ex('insert into otps(channel,target,code_hash,expires_at,attempts,created_at) values(?,?,?,?,0,?)', (ch, target, otp_hash(ch, target, code), now() + OTP_TTL, now()))
        ok = send_email_otp(target, code) if ch == 'email' else send_sms_otp(target, code)
        if not ok:
            ex('delete from otps where channel=? and target=?', (ch, target))
            return self.json(502, {'error': "We couldn't send the code right now. Please try again in a minute."})
        return self.json(200, {'ok': True, 'sentTo': mask(target), 'ttl': OTP_TTL, 'isNew': not exists})

    def otp_verify(self):
        if not self.same_origin(): return self.json(403, {'error': 'Bad origin'})
        d = self.jbody(); ch = d.get('channel'); ip = self.ip()
        target = norm_email(d.get('target')) if ch == 'email' else norm_mobile(d.get('target'))
        code = re.sub(r'\D', '', str(d.get('code') or ''))
        if not target or len(code) != 6: return self.json(400, {'error': 'Please enter the 6-digit code.'})
        if not rate_ok('ip-verify:' + ip, 30, 900): return self.json(429, {'error': 'Too many attempts. Please wait a few minutes.'})
        o = one('select * from otps where channel=? and target=? order by id desc limit 1', (ch, target))
        if not o or o['expires_at'] < now(): return self.json(400, {'error': 'This code has expired. Please ask for a new one.'})
        if o['attempts'] >= OTP_MAX_ATTEMPTS: return self.json(429, {'error': 'Too many wrong codes. Please ask for a new one.'})
        if not hmac.compare_digest(o['code_hash'], otp_hash(ch, target, code)):
            ex('update otps set attempts=attempts+1 where id=?', (o['id'],))
            left = OTP_MAX_ATTEMPTS - o['attempts'] - 1
            return self.json(400, {'error': 'That code is not right. %d tries left.' % left if left > 0 else 'Too many wrong codes. Please ask for a new one.'})
        name = re.sub(r'\s+', ' ', str(d.get('name') or '')).strip()[:60]
        p, err = resolve_person(target if ch == 'email' else None, target if ch == 'sms' else None, name, 'email-otp' if ch == 'email' else 'mobile-otp', d.get('invite') or '')
        if err == 'need_name': return self.json(400, {'error': 'Please enter your full name.', 'needName': True})
        if err: return self.json(403, {'error': err})
        ex('delete from otps where id=?', (o['id'],))
        return self.json(200, {'ok': True, 'redirect': safe_next(d.get('next'))}, [self.start_session(p)])

    # ---- OAuth
    def oauth(self, prov, step):
        cfg = PROVIDERS[prov]()
        if not cfg['on']: return self.redirect('/auth/login?error=' + urllib.parse.quote('That sign-in option is not set up yet.'))
        redirect_uri = OAUTH_ORIGIN + '/auth/%s/callback' % prov
        if step == 'start':
            verifier = secrets.token_urlsafe(48)
            st = {'s': secrets.token_urlsafe(16), 'n': secrets.token_urlsafe(16), 'v': verifier, 'next': safe_next((self.qs.get('next') or [''])[0]),
                  'inv': (self.qs.get('invite') or [''])[0][:64], 'exp': now() + 600}
            challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('=')
            params = {'client_id': cfg['client'], 'response_type': 'code', 'redirect_uri': redirect_uri, 'scope': cfg['scope'], 'state': st['s'],
                      'nonce': st['n'], 'code_challenge': challenge, 'code_challenge_method': 'S256', 'prompt': 'select_account'}
            return self.redirect(cfg['auth'] + '?' + urllib.parse.urlencode(params), [self.cookie('wl_oauth', sign(st), 600)])
        st = unsign(self.cookies().get('wl_oauth', ''))
        clear = self.cookie('wl_oauth', '', 0)
        if not st or (self.qs.get('state') or [''])[0] != st['s'] or not self.qs.get('code'):
            return self.redirect('/auth/login?error=' + urllib.parse.quote('Sign-in was cancelled or timed out. Please try again.'), [clear])
        tok = http_json(cfg['token'], {'client_id': cfg['client'], 'client_secret': cfg['secret'], 'code': self.qs['code'][0], 'grant_type': 'authorization_code',
                                       'redirect_uri': redirect_uri, 'code_verifier': st['v']})
        if 'id_token' not in tok:
            log('[oauth]', prov, 'token error', str(tok.get('error'))[:80])
            return self.redirect('/auth/login?error=' + urllib.parse.quote('Sign-in failed. Please try again.'), [clear])
        c = jwt_claims(tok['id_token'])  # received directly from the provider over TLS
        if c.get('aud') != cfg['client'] or c.get('nonce') != st['n']:
            return self.redirect('/auth/login?error=' + urllib.parse.quote('Sign-in failed. Please try again.'), [clear])
        if prov == 'microsoft':
            if c.get('tid') != MS_TENANT: return self.redirect('/auth/login?error=' + urllib.parse.quote('Please use your Whitelion Microsoft 365 account.'), [clear])
            email = norm_email(c.get('email') or c.get('preferred_username'))
        else:
            email = norm_email(c.get('email')) if c.get('email_verified') in (True, 'true') else None
        if not email: return self.redirect('/auth/login?error=' + urllib.parse.quote('Your account did not share a verified email address.'), [clear])
        p, err = resolve_person(email, None, (c.get('name') or '')[:60], prov, st.get('inv'))
        if err:
            back = ('/join/' + st['inv']) if st.get('inv') else '/auth/login'
            return self.redirect(back + '?error=' + urllib.parse.quote(err), [clear])
        return self.redirect(st['next'], [clear, self.start_session(p)])

    # ---- private / public bot proxy
    def bot_proxy(self, path, query):
        mm = re.fullmatch(r'/bot-api/([a-z0-9\-]{2,40})/(.+)', path)
        if not mm: return self.json(404, {'message': 'not found'})
        slug, sub = mm.group(1), mm.group(2)
        m = self.command
        if not any(m == rm and re.fullmatch(rp, sub) for rm, rp in PROXY_ROUTES): return self.json(404, {'message': 'not found'})
        bot = one('select * from bots where slug=?', (slug,))
        p, _ = self.session()
        if not bot or not bot['enabled']: return self.json(404, {'message': 'Bot not found'})
        if bot['visibility'] != 'public':
            if not p: return self.json(401, {'message': 'Please sign in to use this bot.'})
            if not can_use(p, bot): return self.json(403, {'message': 'You do not have access to this bot.'})
        if m != 'GET' and not self.same_origin(): return self.json(403, {'message': 'Bad origin'})
        if not bot['api_key']: return self.json(503, {'message': 'This bot is not connected yet.'})
        if not rate_ok('proxy:' + (str(p['id']) if p else self.ip()), 40, 60): return self.json(429, {'message': 'Too many requests, please slow down.'})
        qs = urllib.parse.parse_qs(query)
        ctype = self.headers.get('Content-Type') or ''
        data = self.body(limit=15 * 1024 * 1024 if sub == 'audio-to-text' else 262144) if m in ('POST', 'DELETE') else None
        j = None
        if data is not None and 'application/json' in ctype:
            try: j = json.loads(data or b'{}')
            except Exception: return self.json(400, {'message': 'Bad request'})
            if not isinstance(j, dict): return self.json(400, {'message': 'Bad request'})
        if p: uid = 'wlp-%d' % p['id']  # signed-in people: the server decides the Dify user, so nobody can read another person's chats
        else:
            raw = (qs.get('user') or [''])[0] or (str(j.get('user') or '') if j else '')
            uid = 'pub-' + (re.sub(r'[^A-Za-z0-9_\-]', '', raw)[:60] or 'anon')
        if 'user' in qs or m == 'GET': qs['user'] = [uid]
        qstr = urllib.parse.urlencode(qs, doseq=True)
        if j is not None:
            j['user'] = uid
            data = json.dumps(j).encode()
        conn = http.client.HTTPConnection(_dify.hostname, _dify.port or 80, timeout=120)
        hdrs = {'Authorization': 'Bearer ' + bot['api_key'], 'Accept': self.headers.get('Accept') or '*/*'}
        if ctype: hdrs['Content-Type'] = ctype
        if data is not None: hdrs['Content-Length'] = str(len(data))
        conn.request(m, _dify.path + '/' + sub + ('?' + qstr if qstr else ''), body=data, headers=hdrs)
        r = conn.getresponse()
        self.send_response(r.status)
        rct = r.getheader('Content-Type') or 'application/json'
        self.send_header('Content-Type', rct); self.send_header('Cache-Control', 'no-store'); self.send_header('X-Accel-Buffering', 'no')
        self.send_header('Connection', 'close'); self.end_headers()
        self.close_connection = True
        try:
            while True:
                chunk = r.read1(8192)
                if not chunk: break
                self.wfile.write(chunk); self.wfile.flush()
        finally:
            conn.close()

    # ---- knowledge editor API
    def kb_api(self, path, m):
        mm = re.fullmatch(r'/kb-api/([a-z0-9\-]{2,40})/(docs|log|upload|text|doc/([0-9a-f\-]{36})/([0-9a-f\-]{36})/(text|status|delete|replace))', path)
        if not mm: return self.json(404, {'error': 'Not found'})
        p, csrf = self.session()
        if not p: return self.json(401, {'error': 'Please sign in.'})
        bot = one('select * from bots where slug=?', (mm.group(1),))
        if not bot or not is_editor(p, bot):
            log('[kb] denied', contact(p), mm.group(1))
            return self.json(403, {'error': 'You are not a knowledge editor for this bot.'})
        if not DATASET_KEY: return self.json(503, {'error': 'The knowledge API key is not set up on the server.'})
        if not rate_ok('kb:%d' % p['id'], 120, 60): return self.json(429, {'error': 'Too many requests. Please wait a moment.'})
        if m != 'GET' and (not self.same_origin() or not hmac.compare_digest(self.headers.get('X-WL-CSRF') or '', csrf or '')):
            return self.json(403, {'error': 'Session check failed. Reload the page.'})
        dsets = bot_datasets(bot)
        if not dsets: return self.json(400, {'error': 'This bot has no knowledge base linked yet.'})
        act = mm.group(2)
        if act == 'docs' and m == 'GET':
            docs, errors = kb_docs(bot)
            return self.json(200, {'docs': docs, 'errors': errors})
        if act == 'log' and m == 'GET': return self.json(200, {'rows': kb_log_rows(bot['id'], 200)})
        if m != 'POST': return self.json(405, {'error': 'Method not allowed'})
        if act == 'upload': return self.kb_upload(p, bot, dsets, None, None)
        if act == 'text': return self.kb_text(p, bot, dsets)
        ds, doc, op = mm.group(3), mm.group(4), mm.group(5)
        if ds not in dsets or not UUID_RE.fullmatch(doc): return self.json(403, {'error': 'That document is not in this bot\'s knowledge base.'})
        name = kb_doc_name(ds, doc)
        if name is None: return self.json(404, {'error': 'Document not found.'})
        if op == 'text':
            t = kb_doc_text(ds, doc)
            if t is None: return self.json(502, {'error': 'Could not load the document text.'})
            return self.json(200, dict(t, name=name))
        if op == 'replace': return self.kb_upload(p, bot, dsets, ds, doc, name)
        if op == 'status':
            en = bool(self.jbody().get('enabled'))
            st, j = dify_ds('PATCH', '/datasets/%s/documents/status/%s' % (ds, 'enable' if en else 'disable'), {'document_ids': [doc]})
            if st != 200: return self.json(502, {'error': dify_err(j, 'Dify did not change the status')})
            kb_log(p, bot, ds, doc, 'enabled' if en else 'disabled', name)
            return self.json(200, {'ok': True})
        if op == 'delete':
            st, j = dify_ds('DELETE', '/datasets/%s/documents/%s' % (ds, doc))
            if st not in (200, 204): return self.json(502, {'error': dify_err(j, 'Dify did not delete the document')})
            ex('delete from kb_texts where doc_id=?', (doc,))
            kb_log(p, bot, ds, doc, 'deleted', name)
            return self.json(200, {'ok': True})
        return self.json(404, {'error': 'Not found'})

    def kb_upload(self, p, bot, dsets, ds, doc, old_name=None):
        fields, files = parse_multipart(self.headers.get('Content-Type') or '', self._raw)
        ds = ds or fields.get('dataset') or dsets[0]
        if ds not in dsets: return self.json(403, {'error': 'That knowledge base is not linked to this bot.'})
        f = files.get('file')
        if not f: return self.json(400, {'error': 'Choose a file to upload.'})
        fname = clean_name(f[0].replace('\\', '/').rsplit('/', 1)[-1]) or 'document'
        ext, err = check_file(fname, f[1])
        if err: return self.json(413 if 'MB' in err else 400, {'error': err})
        sett = ds_settings(ds)
        size = len(f[1])
        if doc:
            payload = {'process_rule': sett['process_rule']}
            body, ct = build_multipart({'data': json.dumps(payload)}, fname, f[1], KB_EXT[ext])
            st, j = dify_ds('POST', '/datasets/%s/documents/%s/update-by-file' % (ds, doc), body, ct, timeout=180)
        else:
            payload = {'indexing_technique': sett['indexing_technique'], 'doc_form': sett['doc_form'], 'process_rule': sett['process_rule']}
            body, ct = build_multipart({'data': json.dumps(payload)}, fname, f[1], KB_EXT[ext])
            st, j = dify_ds('POST', '/datasets/%s/document/create-by-file' % ds, body, ct, timeout=180)
        del body, files, f
        self._raw = b''
        if st not in (200, 201): return self.json(502, {'error': dify_err(j, 'Dify did not accept the file')})
        d = j.get('document') or {}
        did = d.get('id') or doc
        ex('delete from kb_texts where doc_id=?', (did,))
        kb_log(p, bot, ds, did, 'replaced file' if doc else 'uploaded', fname, ('was %s, ' % old_name if doc and old_name and old_name != fname else '') + '%d KB' % max(1, size // 1024))
        return self.json(200, {'ok': True, 'id': did, 'name': fname})

    def kb_text(self, p, bot, dsets):
        try: d = json.loads(self.body(limit=2_500_000) or b'{}')
        except Exception: return self.json(400, {'error': 'Bad request'})
        ds = d.get('dataset') or dsets[0]
        if ds not in dsets: return self.json(403, {'error': 'That knowledge base is not linked to this bot.'})
        name = clean_name(d.get('name'))
        text = str(d.get('text') or '').replace('\r\n', '\n')
        if not name: return self.json(400, {'error': 'Add a document name.'})
        if not text.strip(): return self.json(400, {'error': 'The document is empty.'})
        if len(text.encode()) > 2_000_000: return self.json(413, {'error': 'The text is too long (2 MB limit). Upload it as a file instead.'})
        if not re.search(r'\.(md|markdown|txt)$', name, re.I): name += '.md'
        sett = ds_settings(ds)
        doc = d.get('doc_id') or ''
        if doc:
            if not UUID_RE.fullmatch(doc): return self.json(400, {'error': 'Bad document id'})
            old = kb_doc_name(ds, doc)
            if old is None: return self.json(404, {'error': 'Document not found.'})
            st, j = dify_ds('POST', '/datasets/%s/documents/%s/update-by-text' % (ds, doc), {'name': name, 'text': text, 'process_rule': sett['process_rule']}, timeout=120)
            action = 'edited'
        else:
            old = None
            st, j = dify_ds('POST', '/datasets/%s/document/create-by-text' % ds, {'name': name, 'text': text, 'indexing_technique': sett['indexing_technique'],
                                                                            'doc_form': sett['doc_form'], 'process_rule': sett['process_rule']}, timeout=120)
            action = 'created'
        if st not in (200, 201): return self.json(502, {'error': dify_err(j, 'Dify did not save the document')})
        did = (j.get('document') or {}).get('id') or doc
        ex('insert or replace into kb_texts values(?,?,?,?,?,?)', (did, ds, name, text, now(), p['id']))
        kb_log(p, bot, ds, did, action, name, ('renamed from %s, ' % old if old and old != name else '') + '%d words' % len(text.split()))
        return self.json(200, {'ok': True, 'id': did, 'name': name})

    # ---- admin
    def admin(self, path, m):
        p, csrf = self.session()
        if not p:
            if path.startswith('/admin/api/'): return self.json(401, {'error': 'Please sign in.'})
            return self.redirect('/auth/login?next=/admin')
        if not is_admin(p):
            if path.startswith('/admin/api/'): return self.json(403, {'error': 'Admins only.'})
            return self.send(403, page('Admins only', '<main class="center"><div class="card"><h1>Admins only</h1><p class="sub">This page is for Whitelion admins.</p><a class="btn-primary" href="/portal">My bots</a></div></main>', body_class='bg'))
        if path in ('/admin', '/admin/'):
            body = topbar(p, 'Access panel', '<a class="lnk" href="/portal">My bots</a>') + '<main class="wrap admin" id="app"><p class="empty">Loading…</p></main><div id="modal" class="modal" hidden></div><div id="toast" class="toast" hidden></div><script src="/admin/assets/qrcode.js"></script><script src="/admin/assets/admin.js?v=4"></script>'
            return self.send(200, page('Access panel · Whitelion', body, '<meta name="csrf" content="%s">' % csrf))
        action = path[len('/admin/api/'):]
        if m == 'GET' and action == 'state': return self.json(200, self.admin_state())
        if m == 'GET' and action == 'kblog': return self.json(200, {'rows': kb_log_rows(None, 500)})
        if m != 'POST': return self.json(405, {'error': 'method'})
        if not self.same_origin() or not hmac.compare_digest(self.headers.get('X-WL-CSRF') or '', csrf):
            return self.json(403, {'error': 'Session check failed. Reload the page.'})
        d = self.jbody(); actor = p['email'] or p['mobile']
        fn = getattr(self, 'a_' + action.replace('/', '_'), None)
        if not fn: return self.json(404, {'error': 'unknown action'})
        res = fn(d, actor)
        if isinstance(res, str): return self.json(400, {'error': res})
        audit(actor, 'admin:' + action, json.dumps({k: v for k, v in d.items() if k != 'api_key'})[:300])
        return self.json(200, {'ok': True, **(res or {}), 'state': self.admin_state()})

    def admin_state(self):
        people = q('select id,name,email,mobile,method,status,is_admin,created_at,last_login from people order by created_at desc')
        mem = q('select m.person_id, m.group_id, m.status, g.name from memberships m join groups_ g on g.id=m.group_id')
        for x in people:
            x['groups'] = [{'id': r['group_id'], 'name': r['name'], 'status': r['status']} for r in mem if r['person_id'] == x['id']]
            x['joined'] = ist_date(x['created_at']); x['last'] = ist_date(x['last_login'], True)
            x['admin'] = is_admin(x); x['initials'] = initials(x['name'])
        groups = q('select * from groups_ order by name')
        bg = q('select * from bot_groups')
        for g in groups:
            g['bot_ids'] = [r['bot_id'] for r in bg if r['group_id'] == g['id']]
            g['members'] = sum(1 for r in mem if r['group_id'] == g['id'] and r['status'] == 'active')
        bots = q('select id,slug,name,description,dify_app_id,api_key,visibility,enabled,public_url,starters,intro,created_at,dataset_ids from bots order by id')
        eds = q('select * from bot_editors')
        for b in bots:
            k = b.pop('api_key') or ''
            b['key_hint'] = ('•••• ' + k[-4:]) if k else ''
            b['group_ids'] = [r['group_id'] for r in bg if r['bot_id'] == b['id']]
            b['dataset_list'] = bot_datasets(b)
            b['editor_person_ids'] = [r['person_id'] for r in eds if r['bot_id'] == b['id'] and r['person_id']]
            b['editor_group_ids'] = [r['group_id'] for r in eds if r['bot_id'] == b['id'] and r['group_id']]
        invites = q('select i.*, g.name group_name from invites i join groups_ g on g.id=i.group_id order by i.created_at desc')
        base = self.origin()
        for i in invites:
            i['state'] = invite_state(i); i['url'] = base + '/join/' + i['token']; i['expires'] = ist_date(i['expires_at']); i['created'] = ist_date(i['created_at'])
        return {'people': people, 'groups': groups, 'bots': bots, 'invites': invites,
                'methods': {'email': EMAIL_ON, 'sms': SMS_ON, 'microsoft': MS_ON, 'google': G_ON}, 'origin': base}

    # admin actions: return None/dict on success, str on error
    def _set_groups(self, pid, gids, via):
        gids = {int(g) for g in (gids or [])}
        cur = {r['group_id']: r for r in q('select * from memberships where person_id=?', (pid,))}
        for g in set(cur) - gids: ex('delete from memberships where person_id=? and group_id=?', (pid, g))
        for g in gids - set(cur): ex('insert into memberships values(?,?,?,?,?)', (pid, g, 'active', now(), via))
    def a_person(self, d, actor):
        name = re.sub(r'\s+', ' ', str(d.get('name') or '')).strip()[:60]
        email = norm_email(d.get('email')) if d.get('email') else None
        mobile = norm_mobile(d.get('mobile')) if d.get('mobile') else None
        if d.get('email') and not email: return 'That email address does not look right.'
        if d.get('mobile') and not mobile: return 'Please enter a valid 10-digit Indian mobile number.'
        if not (email or mobile): return 'Add an email or a mobile number.'
        if not name: return 'Add a name.'
        pid = int(d.get('id') or 0)
        for col, val in (('email', email), ('mobile', mobile)):
            if val:
                o = one('select id from people where %s=?' % col, (val,))
                if o and o['id'] != pid: return 'Someone else already uses this %s.' % col
        if pid: ex('update people set name=?, email=?, mobile=? where id=?', (name, email, mobile, pid))
        else: pid = ex("insert into people(name,email,mobile,method,status,created_at) values(?,?,?,?, 'active', ?)", (name, email, mobile, 'added-by-admin', now()))
        self._set_groups(pid, d.get('group_ids'), 'admin')
    def a_person_approve(self, d, actor):
        pid = int(d.get('id') or 0)
        ex("update people set status='active' where id=? and status='pending'", (pid,))
        ex("update memberships set status='active' where person_id=?", (pid,))
    def a_person_remove(self, d, actor):
        pid = int(d.get('id') or 0)
        x = one('select * from people where id=?', (pid,))
        if not x: return 'Not found.'
        if is_admin(x): return 'You cannot remove an admin.'
        ex("update people set status='removed' where id=?", (pid,)); ex('delete from sessions where person_id=?', (pid,))
    def a_person_restore(self, d, actor):
        ex("update people set status='active' where id=? and status='removed'", (int(d.get('id') or 0),))
    def a_person_delete(self, d, actor):
        pid = int(d.get('id') or 0); x = one('select * from people where id=?', (pid,))
        if not x: return 'Not found.'
        if is_admin(x): return 'You cannot delete an admin.'
        ex('delete from people where id=?', (pid,))
    def a_group(self, d, actor):
        name = str(d.get('name') or '').strip()[:60]
        if not name: return 'Add a group name.'
        gid = int(d.get('id') or 0)
        o = one('select id from groups_ where name=?', (name,))
        if o and o['id'] != gid: return 'A group with this name already exists.'
        if gid: ex('update groups_ set name=?, description=? where id=?', (name, str(d.get('description') or '')[:200], gid))
        else: gid = ex('insert into groups_(name,description,created_at) values(?,?,?)', (name, str(d.get('description') or '')[:200], now()))
        if 'bot_ids' in d:
            ex('delete from bot_groups where group_id=?', (gid,))
            for b in d.get('bot_ids') or []: ex('insert or ignore into bot_groups values(?,?)', (int(b), gid))
    def a_group_delete(self, d, actor):
        gid = int(d.get('id') or 0)
        if one('select 1 from invites where group_id=? and revoked=0 and expires_at>?', (gid, now())): return 'Revoke this group\'s active invite links first.'
        ex('delete from groups_ where id=?', (gid,))
    def a_bot(self, d, actor):
        name = str(d.get('name') or '').strip()[:60]
        slug = re.sub(r'[^a-z0-9\-]', '-', str(d.get('slug') or name).strip().lower()).strip('-')[:40]
        if not name or len(slug) < 2: return 'Add a bot name.'
        ds_ids = None
        if 'dataset_ids' in d:
            ds_ids = [x for x in re.split(r'[\s,]+', str(d.get('dataset_ids') or '').strip().lower()) if x]
            bad = [x for x in ds_ids if not UUID_RE.fullmatch(x)]
            if bad: return 'Knowledge base IDs look like 0917b189-0b90-4b52-bbd6-80703448a07b. Check: %s' % bad[0][:40]
            if ds_ids and not DATASET_KEY: return 'The knowledge API key is not set up on the server yet.'
            for x in ds_ids:
                st, _ = dify_ds('GET', '/datasets/%s' % x)
                if st != 200: return 'Dify has no knowledge base with ID %s.' % x
        bid = int(d.get('id') or 0)
        o = one('select id from bots where slug=?', (slug,))
        if o and o['id'] != bid: return 'Another bot already uses this short name.'
        vis = 'public' if d.get('visibility') == 'public' else 'private'
        st = [s.strip()[:120] for s in (d.get('starters') or []) if str(s).strip()][:6]
        vals = (slug, name, str(d.get('description') or '')[:300], str(d.get('dify_app_id') or '')[:64], vis, 1 if d.get('enabled', True) else 0,
                str(d.get('public_url') or '')[:200], json.dumps(st), str(d.get('intro') or '')[:300])
        if bid: ex('update bots set slug=?,name=?,description=?,dify_app_id=?,visibility=?,enabled=?,public_url=?,starters=?,intro=? where id=?', vals + (bid,))
        else: bid = ex('insert into bots(slug,name,description,dify_app_id,visibility,enabled,public_url,starters,intro,created_at) values(?,?,?,?,?,?,?,?,?,?)', vals + (now(),))
        key = str(d.get('api_key') or '').strip()
        if key:
            if not re.fullmatch(r'app-[A-Za-z0-9]{10,64}', key): return 'The Dify API key should look like app-xxxxxxxx.'
            ex('update bots set api_key=? where id=?', (key, bid))
        if 'group_ids' in d:
            ex('delete from bot_groups where bot_id=?', (bid,))
            for g in d.get('group_ids') or []: ex('insert or ignore into bot_groups values(?,?)', (bid, int(g)))
        if ds_ids is not None: ex('update bots set dataset_ids=? where id=?', (','.join(ds_ids), bid))
        if 'editor_person_ids' in d or 'editor_group_ids' in d:
            ex('delete from bot_editors where bot_id=?', (bid,))
            for x in d.get('editor_person_ids') or []: ex('insert or ignore into bot_editors(bot_id, person_id) values(?,?)', (bid, int(x)))
            for x in d.get('editor_group_ids') or []: ex('insert or ignore into bot_editors(bot_id, group_id) values(?,?)', (bid, int(x)))
        return {'id': bid}
    def a_bot_test(self, d, actor):
        b = one('select * from bots where id=?', (int(d.get('id') or 0),))
        if not b or not b['api_key']: return 'Add the Dify API key first.'
        try:
            req = urllib.request.Request(DIFY_BASE + '/info', headers={'Authorization': 'Bearer ' + b['api_key']})
            with urllib.request.urlopen(req, timeout=10) as r: info = json.loads(r.read())
            return {'message': 'Connected to Dify app "%s".' % (info.get('name') or 'app')}
        except urllib.error.HTTPError as e: return 'Dify said %d. Check the API key.' % e.code
        except Exception as e: return 'Could not reach Dify (%s).' % type(e).__name__
    def a_bot_delete(self, d, actor):
        b = one('select * from bots where id=?', (int(d.get('id') or 0),))
        if b and b['slug'] == 'airbot': return 'AirBot is the public exhibition bot. Turn it off instead of deleting it.'
        ex('delete from bots where id=?', (int(d.get('id') or 0),))
    def a_invite(self, d, actor):
        gid = int(d.get('group_id') or 0)
        if not one('select 1 from groups_ where id=?', (gid,)): return 'Pick a group.'
        try:
            y, mo, da = [int(x) for x in str(d.get('expires') or '').split('-')]
            exp = calendar.timegm((y, mo, da, 23, 59, 59, 0, 0, 0)) - IST  # end of that day in IST
        except Exception: return 'Pick an expiry date.'
        if exp < now(): return 'The expiry date is in the past.'
        mx = d.get('max_uses')
        mx = int(mx) if str(mx or '').strip().isdigit() and int(mx) > 0 else None
        tok = secrets.token_urlsafe(12)
        iid = ex('insert into invites(token,group_id,label,expires_at,max_uses,auto_approve,created_at) values(?,?,?,?,?,?,?)',
                 (tok, gid, str(d.get('label') or '')[:80], exp, mx, 1 if d.get('auto_approve') else 0, now()))
        return {'id': iid, 'url': self.origin() + '/join/' + tok}
    def a_invite_revoke(self, d, actor):
        ex('update invites set revoked=1 where id=?', (int(d.get('id') or 0),))

# ---------------------------------------------------------------- knowledge editor (per-bot Dify dataset editing)
DATASET_KEY = E('DIFY_DATASET_API_KEY', '')
KB_EXT = {'pdf': 'application/pdf', 'docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
          'md': 'text/markdown', 'markdown': 'text/markdown', 'txt': 'text/plain'}
KB_TEXT_EXT = ('md', 'markdown', 'txt')
KB_MAX = 15 * 1024 * 1024
DEFAULT_RULE = {'mode': 'custom', 'rules': {'pre_processing_rules': [{'id': 'remove_extra_spaces', 'enabled': True}, {'id': 'remove_urls_emails', 'enabled': False}],
                                            'segmentation': {'separator': '\n\n', 'max_tokens': 1000, 'chunk_overlap': 50}}}
UUID_RE = re.compile(r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}')
_ds_cache = {}
SC = '</' + 'script>'

KB_SCHEMA = '''
create table if not exists bot_editors(bot_id integer not null references bots(id) on delete cascade,
  person_id integer references people(id) on delete cascade, group_id integer references groups_(id) on delete cascade);
create unique index if not exists bot_editors_u on bot_editors(bot_id, ifnull(person_id, 0), ifnull(group_id, 0));
create table if not exists kb_texts(doc_id text primary key, dataset_id text, name text, text text, updated_at integer, updated_by integer);
create table if not exists kb_log(id integer primary key, ts integer, person_id integer, who_name text, who_contact text, bot_id integer,
  bot_name text, dataset_id text, doc_id text, action text, doc_name text, detail text);
'''

def kb_init():
    with WLOCK:
        db().executescript(KB_SCHEMA)
        cols = [r['name'] for r in q('pragma table_info(bots)')]
        if 'dataset_ids' not in cols: db().execute("alter table bots add column dataset_ids text default ''")
        if E('AIRBOT_DATASET_ID'):
            db().execute("update bots set dataset_ids=? where slug='airbot' and ifnull(dataset_ids,'')=''", (E('AIRBOT_DATASET_ID'),))

def bot_datasets(bot): return [x for x in re.split(r'[\s,]+', (bot or {}).get('dataset_ids') or '') if UUID_RE.fullmatch(x)]

def is_editor(p, bot):
    if not p or not bot: return False
    if is_admin(p): return True
    if p['status'] != 'active': return False
    return bool(one('''select 1 from bot_editors e where e.bot_id=? and (e.person_id=? or e.group_id in
        (select group_id from memberships where person_id=? and status='active')) limit 1''', (bot['id'], p['id'], p['id'])))

def editable_bots(p):
    if not p: return []
    return [b for b in q('select * from bots order by name') if bot_datasets(b) and is_editor(p, b)]

def contact(p): return p.get('email') or ('+' + p['mobile'] if p.get('mobile') else '')

def kb_log(p, bot, ds, doc_id, action, doc_name, detail=''):
    ex('insert into kb_log(ts,person_id,who_name,who_contact,bot_id,bot_name,dataset_id,doc_id,action,doc_name,detail) values(?,?,?,?,?,?,?,?,?,?,?)',
       (now(), p['id'], p['name'], contact(p), bot['id'], bot['name'], ds, doc_id or '', action, (doc_name or '')[:200], str(detail)[:300]))

def kb_log_rows(bot_id=None, limit=300):
    rows = q('select * from kb_log %s order by id desc limit %d' % ('where bot_id=?' if bot_id else '', int(limit)), (bot_id,) if bot_id else ())
    for r in rows: r['when'] = ist_date(r['ts'], True)
    return rows

def dify_ds(method, path, body=None, ctype='application/json', timeout=60):
    """Dify Knowledge API with the server-side dataset key. Returns (status, json)."""
    conn = http.client.HTTPConnection(_dify.hostname, _dify.port or 80, timeout=timeout)
    hdrs = {'Authorization': 'Bearer ' + DATASET_KEY, 'Accept': 'application/json'}
    if body is not None:
        if isinstance(body, (dict, list)): body = json.dumps(body).encode()
        hdrs['Content-Type'] = ctype; hdrs['Content-Length'] = str(len(body))
    try:
        conn.request(method, _dify.path + path, body=body, headers=hdrs)
        r = conn.getresponse(); raw = r.read()
        try: return r.status, json.loads(raw or b'{}')
        except Exception: return r.status, {'message': raw[:200].decode('utf-8', 'replace')}
    except Exception as e:
        return 599, {'message': 'Could not reach Dify (%s)' % type(e).__name__}
    finally: conn.close()

def ds_settings(ds):
    """Indexing settings to reuse for new documents: same technique, form and segmentation as the dataset's existing docs."""
    c = _ds_cache.get(ds)
    if c and c[0] > now(): return c[1]
    st, j = dify_ds('GET', '/datasets/%s' % ds)
    out = {'indexing_technique': (j.get('indexing_technique') if st == 200 else None) or 'economy',
           'doc_form': (j.get('doc_form') if st == 200 else None) or 'text_model', 'process_rule': DEFAULT_RULE, 'name': j.get('name') if st == 200 else ''}
    st, dl = dify_ds('GET', '/datasets/%s/documents?page=1&limit=5' % ds)
    for d in (dl.get('data') or []) if st == 200 else []:
        st2, dj = dify_ds('GET', '/datasets/%s/documents/%s?metadata=without' % (ds, d['id']))
        r = dj.get('dataset_process_rule') if st2 == 200 else None
        if r and r.get('rules'):
            out['process_rule'] = {'mode': r.get('mode') or 'custom', 'rules': {k: v for k, v in r['rules'].items() if v is not None}}
            break
    _ds_cache[ds] = (now() + 600, out)
    return out

def dify_err(j, fallback):
    m = (j or {}).get('message') or (j or {}).get('code') or ''
    return (fallback + (': ' + str(m)[:160] if m else '')).strip()

def kb_docs(bot):
    out, errors = [], []
    for ds in bot_datasets(bot):
        page = 1
        while page <= 20:
            st, j = dify_ds('GET', '/datasets/%s/documents?page=%d&limit=100' % (ds, page))
            if st != 200:
                errors.append(dify_err(j, 'Could not list knowledge base %s' % ds[:8])); break
            for d in j.get('data') or []:
                info = (d.get('data_source_detail_dict') or {}).get('upload_file') or {}
                ext = (info.get('extension') or (d['name'].rsplit('.', 1)[-1] if '.' in d['name'] else '')).lower()
                last = one('select ts, who_name, action from kb_log where doc_id=? order by id desc limit 1', (d['id'],))
                upd = max(int(d.get('created_at') or 0), int(last['ts']) if last else 0)
                out.append({'id': d['id'], 'dataset': ds, 'name': d['name'], 'words': d.get('word_count') or 0, 'enabled': bool(d.get('enabled')),
                            'status': d.get('display_status') or d.get('indexing_status'), 'indexing': d.get('indexing_status'), 'error': d.get('error'),
                            'updated': ist_date(upd, True), 'updated_ts': upd, 'by': (last['who_name'] if last else ''),
                            'editable': ext in KB_TEXT_EXT, 'ext': ext})
            if not j.get('has_more'): break
            page += 1
    out.sort(key=lambda x: -x['updated_ts'])
    return out, errors

def kb_doc_text(ds, doc):
    saved = one('select * from kb_texts where doc_id=?', (doc,))
    if saved: return {'text': saved['text'], 'source': 'saved'}
    segs, page = [], 1
    while page <= 50:
        st, j = dify_ds('GET', '/datasets/%s/documents/%s/segments?page=%d&limit=100' % (ds, doc, page))
        if st != 200: return None
        segs += j.get('data') or []
        if not j.get('has_more'): break
        page += 1
    segs.sort(key=lambda s: s.get('position') or 0)
    return {'text': '\n\n'.join((s.get('content') or '').strip() for s in segs), 'source': 'indexed'}

def kb_doc_name(ds, doc):
    st, j = dify_ds('GET', '/datasets/%s/documents/%s?metadata=without' % (ds, doc))
    return (j.get('name') if st == 200 else None)

def clean_name(n):
    n = re.sub(r'[\x00-\x1f"\\/<>:|?*]+', ' ', str(n or '')).strip()
    n = re.sub(r'\s+', ' ', n)
    return n[:120]

def parse_multipart(ctype, body):
    m = re.search(r'boundary="?([^";]+)"?', ctype or '')
    if not m: return {}, {}
    b = b'--' + m.group(1).encode()
    fields, files = {}, {}
    pos = body.find(b)
    while pos >= 0:
        start = pos + len(b)
        if body[start:start + 2] == b'--': break
        start += 2
        nxt = body.find(b'\r\n' + b, start)
        if nxt < 0: break
        he = body.find(b'\r\n\r\n', start, nxt)
        if he < 0: break
        hdr = body[start:he].decode('utf-8', 'replace')
        dn = re.search(r'\bname="([^"]*)"', hdr); fn = re.search(r'filename="([^"]*)"', hdr)
        if dn:
            if fn: files[dn.group(1)] = (fn.group(1), body[he + 4:nxt])
            else: fields[dn.group(1)] = body[he + 4:nxt].decode('utf-8', 'replace')
        pos = nxt + 2
    return fields, files

def build_multipart(fields, fname, fdata, fctype):
    bd = '----wlkb' + secrets.token_hex(12)
    head = b''.join(('--%s\r\nContent-Disposition: form-data; name="%s"\r\n\r\n%s\r\n' % (bd, k, v)).encode() for k, v in fields.items())
    head += ('--%s\r\nContent-Disposition: form-data; name="file"; filename="%s"\r\nContent-Type: %s\r\n\r\n' % (bd, fname.replace('"', ''), fctype)).encode()
    return head + fdata + ('\r\n--%s--\r\n' % bd).encode(), 'multipart/form-data; boundary=' + bd

def check_file(fname, data):
    ext = fname.rsplit('.', 1)[-1].lower() if '.' in fname else ''
    if ext not in KB_EXT: return None, 'Only PDF, DOCX, MD and TXT files can be uploaded.'
    if not data: return None, 'The file is empty.'
    if len(data) > KB_MAX: return None, 'Files can be up to 15 MB.'
    if ext == 'pdf' and not data[:1024].lstrip().startswith(b'%PDF'): return None, 'This file does not look like a PDF.'
    if ext == 'docx' and not data.startswith(b'PK'): return None, 'This file does not look like a Word (.docx) file.'
    if ext in KB_TEXT_EXT:
        try: data.decode('utf-8')
        except UnicodeDecodeError: return None, 'Text files must be saved as UTF-8.'
    return ext, None

def knowledge_index_page(p):
    bots = editable_bots(p)
    cards = ''.join(('<a class="bot-card" href="/portal/knowledge/%s"><span class="bot-ic">%s</span><span class="bot-txt"><strong>%s</strong>'
                     '<span>Add, edit or remove what this bot knows</span></span><span class="pill priv">Editor</span></a>') % (esc(b['slug']), esc(initials(b['name'])), esc(b['name'])) for b in bots)
    body = '%s<main class="wrap"><section class="hello"><h1>Update knowledge</h1><p class="sub">Bots whose knowledge you can update.</p></section><section class="bot-list">%s</section></main>' % (
        topbar(p, 'Update knowledge', '<a class="lnk" href="/portal">My bots</a>'), cards or '<p class="empty">You are not a knowledge editor for any bot yet.</p>')
    return page('Update knowledge · Whitelion', body)

def knowledge_page(p, bot, csrf):
    dsets = bot_datasets(bot)
    cfg = {'slug': bot['slug'], 'name': bot['name'], 'datasets': [{'id': d, 'name': ds_settings(d).get('name') or d[:8]} for d in dsets],
           'admin': is_admin(p), 'maxMb': KB_MAX // (1024 * 1024)}
    links = '<a class="lnk" href="/admin">Access panel</a>' if is_admin(p) else '<a class="lnk" href="/portal">My bots</a>'
    body = (topbar(p, 'Update knowledge', links) + '<main class="wrap kb" id="kb"><p class="empty">Loading…</p></main><div id="modal" class="modal" hidden></div>'
            '<div id="toast" class="toast" hidden></div><script>window.WL_KB=%s;' % json.dumps(cfg).replace('</', '<\\/') + SC + '<script src="/portal/assets/kb.js?v=2">' + SC)
    return page('Update knowledge · %s' % bot['name'], body, '<meta name="csrf" content="%s">' % csrf)

def kb_section(p):
    bots = editable_bots(p)
    if not bots: return ''
    cards = ''.join(('<a class="bot-card" href="/portal/knowledge/%s"><span class="bot-ic kb-ic">KB</span><span class="bot-txt"><strong>%s</strong>'
                     '<span>Update what this bot knows</span></span><span class="pill priv">Editor</span></a>') % (esc(b['slug']), esc(b['name'])) for b in bots)
    return '<section class="hello" style="margin-top:22px"><h2>Update knowledge</h2><p class="sub">You are a knowledge editor for these bots.</p></section><section class="bot-list">%s</section>' % cards

def main():
    init_db()
    kb_init()
    host, port = LISTEN.rsplit(':', 1)
    srv = ThreadingHTTPServer((host, int(port)), H)
    srv.daemon_threads = True
    log('wl-access listening on', LISTEN, '| email', EMAIL_ON, 'sms', SMS_ON, 'microsoft', MS_ON, 'google', G_ON, '| test sink', bool(TEST_SINK))
    srv.serve_forever()

if __name__ == '__main__':
    main()
