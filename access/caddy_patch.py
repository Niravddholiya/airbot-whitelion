import re
p='/etc/caddy/Caddyfile'; s=open(p).read()
blk='''    # Team login, admin panel, My bots portal and private bot proxy (wl-access service)
    @access path /auth /auth/* /portal /portal/* /admin /admin/* /join/* /bot-api/*
    handle @access {
        reverse_proxy 127.0.0.1:8790 {
            flush_interval -1
        }
    }

    # Custom chat frontend at the site root'''
if '@access' not in s:
    s=s.replace('    # Custom chat frontend at the site root', blk, 1)
    open(p+'.new','w').write(s)
    print('written')
