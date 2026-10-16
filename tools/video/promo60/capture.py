import os
"""Record real RP Forge UI flows at 1920x1080 (1440x810 layout rendered at 4/3 scale).

usage: capture3.py <out_dir> <build|convert|fix|shot>
Frames come from a Page.captureScreenshot loop (~14 fps); the demo backend runs at
half speed, so the edit plays the footage at 2x.
"""
import asyncio, base64, json, os, sys, time, urllib.request
from playwright.async_api import async_playwright

API = "http://localhost:8010"; WEB = "http://localhost:5173"
OUT, SCEN = sys.argv[1], sys.argv[2]
os.makedirs(OUT, exist_ok=True)
EMAIL = os.getenv("DEMO_EMAIL", "owner@nightcity.gg")
A = os.getenv("ASSETS")
VW, VH, SCALE = 1440, 810, 4 / 3
CPS = float(os.getenv("CPS", "13"))

def login():
    req = urllib.request.Request(API + "/auth/login", data=json.dumps({"email": EMAIL, "password": "ChatDemo!2026"}).encode(),
                                 headers={"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req))

async def type_human(pg, text):
    for ch in text:
        await pg.keyboard.type(ch)
        await asyncio.sleep(1.0 / CPS * (2.0 if ch in ",.:" else 1.0))

async def main():
    auth = login()
    frames, marks = [], {}
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/opt/pw-browsers/chromium-1194/chrome-linux/chrome",
                                    args=["--force-color-profile=srgb"])
        ctx = await b.new_context(viewport={"width": VW, "height": VH}, device_scale_factor=1)
        await ctx.add_init_script(
            f"localStorage.setItem('rpforge_token', {json.dumps(auth['access_token'])});"
            f"localStorage.setItem('rpforge_user', {json.dumps(json.dumps(auth['user']))});")
        pg = await ctx.new_page()
        path = {"build": "/scriptforge", "convert": "/scriptforge?mode=convert",
                "fix": "/scriptforge?mode=fix", "shot": "/scriptforge"}[SCEN]
        await pg.goto(WEB + path, wait_until="networkidle")
        await pg.evaluate("() => Promise.all([...document.fonts].map(f => f.load()))")
        await pg.wait_for_timeout(800)
        cdp = await ctx.new_cdp_session(pg)
        stop = {"v": False}

        counter = {"n": 0}

        async def grab():
            while not stop["v"]:
                t = time.time()
                r = await cdp.send("Page.captureScreenshot", {"format": "jpeg", "quality": 93, "optimizeForSpeed": True,
                                   "clip": {"x": 0, "y": 0, "width": VW, "height": VH, "scale": SCALE}})
                fp = os.path.join(OUT, f"f{counter['n']:06d}.jpg"); counter["n"] += 1
                with open(fp, "wb") as f:
                    f.write(base64.b64decode(r["data"]))
                frames.append((t, fp))

        async def still(name, scale=2.0):
            r = await cdp.send("Page.captureScreenshot", {"format": "png",
                               "clip": {"x": 0, "y": 0, "width": VW, "height": VH, "scale": scale}})
            with open(os.path.join(OUT, f"still_{name}.png"), "wb") as f:
                f.write(base64.b64decode(r["data"]))

        def mark(name):
            marks[name] = time.time(); print(f"[{name}]", flush=True)

        grabber = asyncio.ensure_future(grab())
        mark("start")
        await pg.wait_for_timeout(1800)
        if SCEN == "build":
            await pg.locator("button[role=switch].switch").click(); mark("plan_on")
            await pg.wait_for_timeout(1200)
            await pg.get_by_label("Message").click(); await pg.wait_for_timeout(500)
            mark("typing")
            await type_human(pg, os.getenv("DEMO_TEXT", "A police MDT for QBCore: search citizens and vehicles, "
                                                        "write incident reports and manage warrants."))
            mark("typed"); await pg.wait_for_timeout(1400)
            await pg.locator("button[type=submit].btn-primary").click(); mark("sent_plan")
            gen = pg.locator(".chat-plan-card button.btn-primary").first
            await gen.wait_for(state="visible", timeout=90000)
            for _ in range(200):
                if await gen.is_enabled(): break
                await pg.wait_for_timeout(100)
            mark("plan_ready"); await pg.wait_for_timeout(1500)
            stop["v"] = True; await grabber; await still("plan"); stop["v"] = False; grabber = asyncio.ensure_future(grab())
            await pg.wait_for_timeout(2500)
            await gen.hover(); await pg.wait_for_timeout(900)
            await gen.click(); mark("generate")
            await pg.locator(".chat-file-tab").first.wait_for(state="visible", timeout=240000)
            mark("files_card"); await pg.wait_for_timeout(3500)
            stop["v"] = True; await grabber; await still("files"); stop["v"] = False; grabber = asyncio.ensure_future(grab())
            tabs = pg.locator(".chat-file-tab")
            names = [(await tabs.nth(i).inner_text()).strip() for i in range(await tabs.count())]
            for want in ("server.lua", "html/index.html", "sql/install.sql"):
                if want in names:
                    await tabs.nth(names.index(want)).click(); mark("tab_" + want); await pg.wait_for_timeout(3000)
            head = pg.locator(".chat-verify-head").first
            if await head.count():
                await head.scroll_into_view_if_needed(); await pg.wait_for_timeout(800)
                await head.click(); mark("verify_open"); await pg.wait_for_timeout(3500)
                stop["v"] = True; await grabber; await still("verify"); stop["v"] = False; grabber = asyncio.ensure_future(grab())
                await pg.wait_for_timeout(1500)
        elif SCEN == "convert":
            async with pg.expect_file_chooser() as fc:
                await pg.get_by_role("button", name="Attach .zip").click()
            await (await fc.value).set_files(os.path.join(A, "rpf_bankheist.zip")); mark("attached")
            await pg.wait_for_timeout(2000)
            await pg.get_by_role("group", name="Convert from").get_by_role("button", name="QBCore").click(); mark("from")
            await pg.wait_for_timeout(1200)
            await pg.get_by_role("group", name="Convert to").get_by_role("button", name="ESX").click(); mark("to")
            await pg.wait_for_timeout(1500)
            btn = pg.locator("button[type=submit].btn-primary")
            await btn.hover(); await pg.wait_for_timeout(900)
            await btn.click(); mark("convert")
            await pg.locator(".chat-file-tab").first.wait_for(state="visible", timeout=240000)
            mark("files_card"); await pg.wait_for_timeout(3000)
            tabs = pg.locator(".chat-file-tab")
            names = [(await tabs.nth(i).inner_text()).strip() for i in range(await tabs.count())]
            if "server.lua" in names:
                await tabs.nth(names.index("server.lua")).click(); mark("tab_server"); await pg.wait_for_timeout(3000)
            stop["v"] = True; await grabber; await still("converted"); stop["v"] = False; grabber = asyncio.ensure_future(grab())
            await pg.wait_for_timeout(1000)
        elif SCEN == "fix":
            async with pg.expect_file_chooser() as fc:
                await pg.get_by_role("button", name="Attach the resource (.zip)").click()
            await (await fc.value).set_files(os.path.join(A, "qb-broken-shop.zip")); mark("attached")
            await pg.wait_for_timeout(1800)
            err = open(os.path.join(A, "console.txt")).read().strip()
            await pg.get_by_label("Console error").click(); await pg.wait_for_timeout(400)
            await pg.get_by_label("Console error").fill(""); mark("paste")
            await pg.keyboard.insert_text(err); await pg.wait_for_timeout(1800)
            btn = pg.locator("button[type=submit].btn-primary")
            await btn.hover(); mark("hover"); await pg.wait_for_timeout(2500)
            stop["v"] = True; await grabber; await still("fix"); stop["v"] = False; grabber = asyncio.ensure_future(grab())
            await pg.wait_for_timeout(800)
        elif SCEN == "shot":
            async with pg.expect_file_chooser() as fc:
                await pg.get_by_role("button", name="Screenshot").click()
            await (await fc.value).set_files(os.path.join(A, "shop_ui.jpg")); mark("attached")
            await pg.wait_for_timeout(2500)
            await pg.get_by_label("Message").click(); await pg.wait_for_timeout(400)
            mark("typing")
            await type_human(pg, "Rebuild this shop UI for QBCore, with my own shop name.")
            mark("typed"); await pg.wait_for_timeout(1500)
            btn = pg.locator("button[type=submit].btn-primary")
            await btn.hover(); await pg.wait_for_timeout(2000)
            stop["v"] = True; await grabber; await still("shot"); stop["v"] = False; grabber = asyncio.ensure_future(grab())
            await pg.wait_for_timeout(800)
        mark("end")
        stop["v"] = True
        await grabber
        await b.close()
    frames.sort()
    json.dump({"frames": frames, "marks": marks}, open(os.path.join(OUT, "frames.json"), "w"))
    span = frames[-1][0] - frames[0][0]
    print(f"{len(frames)} frames, {span:.1f}s, {len(frames)/span:.1f} fps", flush=True)

asyncio.run(main())
