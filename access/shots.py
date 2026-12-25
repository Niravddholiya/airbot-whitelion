import json, subprocess, time, re
from playwright.sync_api import sync_playwright
BASE='http://168.144.119.9'; OUT='/workspace/airqube-bot/screens/access/'
SSH=['ssh','-i','/workspace/airqube-bot/ssh/id_ed25519','root@168.144.119.9']
def code_for(t):
    for _ in range(30):
        out=subprocess.run(SSH+['grep',' '+t+' ','/var/lib/wl-access/otp-test-sink.log'],capture_output=True,text=True).stdout.strip().splitlines()
        if out: return out[-1].split()[-1]
        time.sleep(0.5)
def otp_login(page, email, name=None):
    if name: page.fill('#nameIn', name)
    page.fill('#emailIn', email); page.click('#goBtn'); page.wait_for_selector('#codeRow:not([hidden])')
    return code_for(email)
with sync_playwright() as p:
    b=p.chromium.launch()
    dev=dict(viewport={'width':390,'height':844},device_scale_factor=2,is_mobile=True,has_touch=True)
    c1=b.new_context(**dev); pg=c1.new_page()
    pg.goto(BASE+'/auth/login'); pg.wait_for_load_state('networkidle'); pg.screenshot(path=OUT+'01-sign-in.png')
    code=otp_login(pg,'admin-test@test.invalid'); pg.screenshot(path=OUT+'02-sign-in-code-step.png')
    pg.fill('#codeIn',code); pg.wait_for_url('**/portal'); pg.wait_for_load_state('networkidle')
    pg.goto(BASE+'/admin'); pg.wait_for_selector('.tabs')
    csrf=pg.get_attribute('meta[name=csrf]','content')
    def api(path, body):
        return pg.evaluate('''async ([p,b,c])=>{const r=await fetch('/admin/api/'+p,{method:'POST',headers:{'Content-Type':'application/json','X-WL-CSRF':c},body:JSON.stringify(b)});return await r.json()}''',[path,body,csrf])
    st=pg.evaluate("fetch('/admin/api/state').then(r=>r.json())"); G={g['name']:g['id'] for g in st['groups']}
    api('bot',{'name':'R&D Firmware Bot','slug':'zz-demo-rnd','description':'Demo private bot for the R&D team','visibility':'private','enabled':True,'group_ids':[G['R&D'],G['Staff']]})
    i1=api('invite',{'group_id':G['Electrician'],'label':'Demo: Surat electricians meet','expires':'2027-01-31','max_uses':'50','auto_approve':False})
    i2=api('invite',{'group_id':G['Channel Partner'],'label':'Demo: Channel partners','expires':'2027-03-31','auto_approve':True})
    c2=b.new_context(**dev); q=c2.new_page(); q.goto(i1['url']); q.wait_for_load_state('networkidle'); q.screenshot(path=OUT+'03-invite-sign-in.png')
    code=otp_login(q,'demo1@test.invalid','Ramesh Patel'); q.fill('#codeIn',code); q.wait_for_url('**/portal'); q.wait_for_load_state('networkidle'); q.screenshot(path=OUT+'04-invite-pending.png')
    c3=b.new_context(**dev); r=c3.new_page(); r.goto(i2['url']); code=otp_login(r,'demo2@test.invalid','Priya Shah'); r.fill('#codeIn',code); r.wait_for_url('**/portal'); r.wait_for_load_state('networkidle'); r.screenshot(path=OUT+'05-partner-my-bots.png')
    pg.goto(BASE+'/admin#people'); pg.reload(); pg.wait_for_selector('.item'); pg.screenshot(path=OUT+'06-admin-people.png',full_page=True)
    pg.click('[data-tab=invites]'); pg.wait_for_selector('.linkbox'); pg.screenshot(path=OUT+'07-admin-invite-links.png',full_page=True)
    pg.click('[data-act=qr] >> nth=0'); pg.wait_for_selector('.qr img'); time.sleep(0.3); pg.screenshot(path=OUT+'08-invite-qr.png')
    pg.click('#mClose'); pg.click('[data-act=newInvite]'); pg.wait_for_selector('#mf'); time.sleep(0.3); pg.screenshot(path=OUT+'09-new-invite-form.png')
    pg.click('#mClose'); pg.click('[data-tab=bots]'); pg.wait_for_selector('.item'); pg.screenshot(path=OUT+'10-admin-bots.png',full_page=True)
    pg.click('[data-tab=groups]'); pg.wait_for_selector('.item'); pg.screenshot(path=OUT+'11-admin-groups.png',full_page=True)
    pg.goto(BASE+'/portal'); pg.wait_for_load_state('networkidle'); pg.screenshot(path=OUT+'12-admin-my-bots.png')
    pg.goto(BASE+'/portal/chat/zz-demo-rnd'); pg.wait_for_load_state('networkidle'); time.sleep(0.5); pg.screenshot(path=OUT+'13-private-bot-chat.png')
    b.close()
print('done')
