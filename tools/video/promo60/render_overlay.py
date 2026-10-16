import os
"""Render overlay.html (window.render(t)) to a transparent video or stills.

usage: render_overlay.py out.mov            full 60 s, qtrle with alpha
       render_overlay.py out_dir --stills 1.0 9.5 ...
"""
import asyncio, json, os, subprocess, sys
from playwright.async_api import async_playwright
HERE = os.path.dirname(os.path.abspath(__file__))
SCENE = os.path.join(HERE, "overlay.html")

async def main():
    out = sys.argv[1]
    stills = [float(x) for x in sys.argv[sys.argv.index("--stills") + 1:] if not x.startswith("--") and x.replace(".", "").isdigit()] if "--stills" in sys.argv else None
    edl = json.load(open(os.path.join(HERE, "edl.json"))) if os.path.exists(os.path.join(HERE, "edl.json")) else {}
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/opt/pw-browsers/chromium-1194/chrome-linux/chrome",
                                    args=["--allow-file-access-from-files", "--force-color-profile=srgb"])
        pg = await b.new_page(viewport={"width": 1920, "height": 1080}, device_scale_factor=1)
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        await pg.goto("file://" + SCENE, wait_until="load")
        key = sys.argv[sys.argv.index("--key") + 1] if "--key" in sys.argv else "overlay"
        await pg.evaluate("e => { window.EDL = e }", edl.get(key, {}))
        await pg.evaluate("() => Promise.all([...document.fonts].map(f => f.load()))")
        await pg.evaluate("() => document.fonts.ready")
        missing = await pg.evaluate("() => ['900 40px Outfit','500 40px Inter','400 40px \"JetBrains Mono\"'].filter(f => !document.fonts.check(f))")
        if missing: print("missing fonts", missing)
        if errs: print("page errors", errs); sys.exit(1)
        if stills is not None:
            os.makedirs(out, exist_ok=True)
            for t in stills:
                await pg.evaluate("t => window.render(t)", t)
                await pg.screenshot(path=os.path.join(out, f"ov_{t:05.2f}.png"), omit_background=True)
            await b.close(); return
        scene = await pg.evaluate("() => window.SCENE")
        fps, dur = scene["fps"], scene["duration"]
        ff = subprocess.Popen(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "image2pipe", "-framerate", str(fps),
                               "-i", "-", "-c:v", "qtrle", "-pix_fmt", "argb", out], stdin=subprocess.PIPE)
        n = int(round(dur * fps))
        for i in range(n):
            await pg.evaluate("t => window.render(t)", i / fps)
            buf = await pg.screenshot(type="png", omit_background=True)
            ff.stdin.write(buf)
            if i % 150 == 0: print(f"{i}/{n}", flush=True)
        ff.stdin.close(); ff.wait()
        sfx = await pg.evaluate("() => window.SFX")
        json.dump(sfx, open(os.path.splitext(out)[0] + ".sfx.json", "w"))
        await b.close()

asyncio.run(main())
