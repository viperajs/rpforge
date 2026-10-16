import os
"""Render scenes.html#<mode> to an opaque mp4 (or stills)."""
import asyncio, os, subprocess, sys
from playwright.async_api import async_playwright
HERE = os.path.dirname(os.path.abspath(__file__))
async def main():
    mode, out = sys.argv[1], sys.argv[2]
    stills = [float(x) for x in sys.argv[sys.argv.index("--stills") + 1:]] if "--stills" in sys.argv else None
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/opt/pw-browsers/chromium-1194/chrome-linux/chrome",
                                    args=["--allow-file-access-from-files", "--force-color-profile=srgb"])
        pg = await b.new_page(viewport={"width": 1920, "height": 1080})
        errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
        await pg.goto(f"file://{HERE}/scenes.html#{mode}", wait_until="load")
        await pg.evaluate("() => Promise.all([...document.fonts].map(f => f.load()))")
        if errs: print(errs); sys.exit(1)
        sc = await pg.evaluate("() => window.SCENE")
        if stills is not None:
            os.makedirs(out, exist_ok=True)
            for t in stills:
                await pg.evaluate("t => window.render(t)", t)
                await pg.screenshot(path=f"{out}/{mode}_{t:05.2f}.png")
            await b.close(); return
        ff = subprocess.Popen(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "image2pipe", "-framerate", "30", "-i", "-",
                               "-c:v", "libx264", "-preset", "slow", "-crf", "14", "-pix_fmt", "yuv420p", out], stdin=subprocess.PIPE)
        n = int(round(sc["duration"] * 30))
        for i in range(n):
            await pg.evaluate("t => window.render(t)", i / 30)
            ff.stdin.write(await pg.screenshot(type="jpeg", quality=95))
        ff.stdin.close(); ff.wait(); await b.close()
        print("rendered", out, n, "frames")
asyncio.run(main())
