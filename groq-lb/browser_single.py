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
        await pg.evaluate("localStorage.clear(); sessionStorage.clear()")
        await pg.reload(wait_until='networkidle')
        if await pg.locator('#nameInput').is_visible():
            await pg.fill('#nameInput','Load Test'); await pg.fill('#phoneInput','9999999999')
            await pg.click('.btn-primary'); await pg.wait_for_timeout(600)
        await pg.screenshot(path='lb-01-welcome.png')
        q='What is the warranty on AirQube products?'
        await pg.fill('#textInput', q)
        t0=time.time()
        await pg.click('#sendBtn')
        samples=[]
        while time.time()-t0 < 60:
            n = await pg.evaluate("(document.querySelectorAll('.bubble.bot').length ? document.querySelectorAll('.bubble.bot')[document.querySelectorAll('.bubble.bot').length-1].innerText.length : 0)")
            samples.append((round(time.time()-t0,2), n))
            done = await pg.evaluate("!document.querySelector('.typing') && !document.querySelector('#sendBtn').disabled")
            if done and n>0 and time.time()-t0>1: break
            await pg.wait_for_timeout(100)
        await pg.wait_for_timeout(500)
        a = await pg.locator('.bubble.bot').last.inner_text()
        bold = await pg.locator('.bubble.bot').last.locator('strong, b').count()
        li = await pg.locator('.bubble.bot').last.locator('li').count()
        await pg.screenshot(path='lb-02-single-answer.png')
        growth = sorted(set(n for _,n in samples if n>0))
        print(json.dumps({'q':q,'answer':a,'bold':bold,'li':li,'distinct_lengths_seen':len(growth),'lengths':growth[:20],'secs':round(time.time()-t0,2),'errors':errs}, ensure_ascii=False))
        await b.close()
asyncio.run(main())
