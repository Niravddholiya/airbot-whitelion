import asyncio, json, time
from playwright.async_api import async_playwright
BASE='http://168.144.119.9'
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path='/usr/bin/google-chrome')
        ctx = await b.new_context(viewport={'width':390,'height':844}, device_scale_factor=2, is_mobile=True, has_touch=True)
        pg = await ctx.new_page()
        errs=[]; pg.on('pageerror', lambda e: errs.append(str(e)))
        await pg.goto(BASE+'/', wait_until='networkidle')
        await pg.evaluate("""
          window.__reads=[]; const of=window.fetch;
          window.fetch=async function(...a){ const r=await of.apply(this,a); if(String(a[0]).includes('chat-messages') && r.body){ const t0=performance.now(); const [s1,s2]=r.body.tee(); const rd=s1.getReader(); (async()=>{while(true){const c=await rd.read(); if(c.done) break; window.__reads.push([Math.round(performance.now()-t0), c.value.length]);}})(); return new Response(s2,{status:r.status,headers:r.headers}); } return r; };
        """)
        if await pg.locator('#nameInput').is_visible():
            await pg.fill('#nameInput','Load Test'); await pg.fill('#phoneInput','9999999999')
            await pg.click('.btn-primary'); await pg.wait_for_timeout(600)
        await pg.fill('#textInput', 'Is Zigbee as good as KNX? Compare them briefly.')
        await pg.click('#sendBtn')
        await pg.wait_for_timeout(1500)
        mid = await pg.locator('.bubble.bot').last.inner_text()
        await pg.screenshot(path='fix-stream-mid.png')
        try:
            await pg.wait_for_function("!document.querySelector('.typing') && !document.querySelector('#sendBtn').disabled", timeout=90000)
        except Exception as e: print('wait fail', e)
        await pg.wait_for_timeout(500)
        a = await pg.locator('.bubble.bot').last.inner_text()
        reads = await pg.evaluate("window.__reads")
        await pg.screenshot(path='fix-stream-final.png')
        nb = await pg.locator('.bubble.bot').count(); nu = await pg.locator('.bubble.user').count()
        print(json.dumps({'bot_bubbles':nb,'user_bubbles':nu,'mid_len':len(mid),'final_len':len(a),'network_chunks':len(reads),'first_chunk_ms':reads[0][0] if reads else None,'last_chunk_ms':reads[-1][0] if reads else None,'answer':a,'errors':errs}, ensure_ascii=False))
        await b.close()
asyncio.run(main())
