import os
"""RP Forge 60 s promo — frame-accurate compositor.

Builds the picture frame by frame in Python (PIL affine transforms for smooth,
sub-pixel punch-ins and speed ramps), lays the graphics layer (overlay.mov,
alpha) on top, then muxes the audio mix made by mix_audio().

usage: edit.py <out.mp4> [--from T --to T] [--no-overlay] [--stills t1 t2 ...]
Sources: AI shots in gen/clips/<ID>.mp4 (falls back to gen/ph/<ID>.mp4),
real UI captures in cap/*.mp4, NUI demo from promo/nui-demos.
"""
import json, os, subprocess, sys, math
import numpy as np
from PIL import Image

S = os.environ.get("PROMO60_WORK", os.path.join(os.path.dirname(os.path.abspath(__file__)), "work"))
REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
W, H, FPS, DUR = 1920, 1080, 30, 60.0


def ai(i):
    p = f"{S}/gen/clips/{i}.mp4"
    return p if os.path.exists(p) else f"{S}/gen/ph/{i}.mp4"


CAP = lambda n: f"{S}/cap/{n}.mp4"
NUI = NUI_MDT = f"{REPO}/promo/nui-demos/mdt.mp4"

# ---------------------------------------------------------------------------
# Edit decision list. Each segment: out window [a, b), source, and a piecewise
# map from output time to source time ("map": [(out_t, src_t), ...] linear
# between points), plus zoom keyframes ("z": [(out_t, zoom, cx, cy), ...] in
# 1920x1080 source pixels, eased). "xin": crossfade length from the previous
# segment (the previous one keeps playing underneath).
# ---------------------------------------------------------------------------
def seg(name, a, b, src, m, z=None, xin=0.0, grade=None, audio=None):
    return dict(name=name, a=a, b=b, src=src, map=m, z=z or [(a, 1.0, 960, 540), (b, 1.0, 960, 540)],
                xin=xin, grade=grade, audio=audio)


def lin(a, b, s0, speed=1.0):
    return [(a, s0), (b, s0 + (b - a) * speed)]


EDL = [
    seg("hook", 0.0, 2.85, None, lin(0, 2.85, 0)),
    seg("dev3am", 2.85, 7.95, ai("S02"), lin(2.85, 7.95, 0.5), [(2.85, 1.0, 960, 540), (7.95, 1.07, 960, 500)], audio=0.55),
    seg("thermite", 7.95, 9.15, ai("S03"), lin(7.95, 9.15, 1.6), [(7.95, 1.04, 960, 540), (9.15, 1.0, 960, 540)], audio=0.6),
    seg("cop", 9.15, 10.65, ai("S04"), lin(9.15, 10.65, 1.0), audio=0.5),
    seg("race", 10.65, 11.85, ai("S05"), lin(10.65, 11.85, 1.2), audio=0.6),
    seg("mechanic", 11.85, 15.65, ai("S06"), lin(11.85, 15.65, 0.6), [(11.85, 1.0, 960, 540), (15.65, 1.08, 960, 540)], audio=0.45),
    seg("devtype", 15.65, 18.0, ai("S07"), lin(15.65, 18.0, 0.4),
        [(15.65, 1.0, 960, 540), (17.55, 1.06, 1080, 520), (18.05, 1.9, 1240, 470)], audio=0.6),
    # --- real UI: the MDT build, plan on (capture runs at half speed) ---
    seg("ui_type", 17.85, 20.95, CAP("build"), [(17.85, 3.2), (20.95, 12.9)],
        [(17.85, 1.22, 1100, 600), (18.35, 1.0, 960, 540), (19.4, 1.25, 1110, 760), (20.95, 1.6, 1147, 850)], xin=0.15),
    seg("ui_plan", 20.95, 22.35, CAP("build"), [(20.95, 14.0), (22.35, 18.6)],
        [(20.95, 1.3, 1147, 470), (22.35, 1.38, 1147, 440)]),
    seg("ui_click", 22.35, 22.85, CAP("build"), [(22.35, 22.9), (22.85, 23.42)],
        [(22.35, 1.5, 1000, 600), (22.85, 1.55, 960, 620)]),
    seg("ui_stream", 22.85, 25.6, CAP("build"), [(22.85, 23.5), (25.6, 46.3)],
        [(22.85, 1.25, 1147, 470), (25.6, 1.32, 1147, 430)]),
    seg("ui_files", 25.6, 27.5, CAP("build"), [(25.6, 49.9), (27.5, 57.4)],
        [(25.6, 1.25, 1147, 560), (27.5, 1.32, 1147, 600)]),
    seg("nui", 27.5, 29.6, NUI, lin(27.5, 29.6, 4.3), [(27.5, 0.84, 960, 455), (29.6, 0.88, 960, 460)], xin=0.12),
    seg("checks", 29.6, 35.1, CAP("build"), [(29.6, 59.7), (35.1, 65.2)],
        [(29.6, 1.25, 1147, 560), (30.3, 1.55, 1147, 520), (35.1, 1.55, 1147, 520)], xin=0.12),
    seg("vault", 35.1, 38.0, ai("S09"), lin(35.1, 38.0, 0.4), [(35.1, 1.0, 960, 540), (38.0, 1.06, 960, 540)], audio=0.6),
    seg("convert1", 38.0, 39.3, CAP("convert"), [(38.0, 1.5), (39.3, 8.0)], [(38.0, 1.42, 1147, 830), (39.3, 1.45, 1147, 830)]),
    seg("convert2", 39.3, 40.5, CAP("convert"), [(39.3, 32.75), (40.5, 35.4)], [(39.3, 1.3, 1147, 430), (40.5, 1.36, 1147, 430)]),
    seg("fix", 40.5, 43.0, CAP("fix"), [(40.5, 1.3), (43.0, 9.4)], [(40.5, 1.32, 1147, 780), (43.0, 1.42, 1147, 770)]),
    seg("shot", 43.0, 45.6, CAP("shot"), [(43.0, 1.4), (45.6, 12.6)], [(43.0, 1.35, 1147, 810), (45.6, 1.48, 1147, 810)]),
    seg("city", 45.6, 48.6, ai("S08"), lin(45.6, 48.6, 1.5), audio=0.5),
    seg("sunrise", 48.6, 51.4, ai("S10"), lin(48.6, 51.4, 0.6), audio=0.5),
    seg("cta", 51.2, 60.0, ai("S11"), [(51.2, 0.0), (60.0, 8.0)], xin=0.6, audio=0.5),
]


PROMO = f"{REPO}/promo"
NUI_HEIST = f"{PROMO}/nui-demos/heist-minigame.mp4"
NUI_HUD = f"{PROMO}/nui-demos/hud.mp4"
MODE = os.getenv("MODE", "ai")
if MODE == "fallback":
    _ui = {s["name"]: s for s in EDL}
    EDL = [
        seg("hook", 0.0, 2.85, None, lin(0, 2.85, 0)),
        seg("console", 2.85, 7.95, f"{S}/gen/fb_console.mp4", lin(2.85, 7.95, 0.6)),
        seg("thermite", 7.95, 9.15, f"{PROMO}/rpforge-heist-broll.mp4", lin(7.95, 9.15, 1.0)),
        seg("cop", 9.15, 10.65, f"{PROMO}/rpforge-mdt-broll.mp4", lin(9.15, 10.65, 0.6)),
        seg("hud", 10.65, 11.85, NUI_HUD, lin(10.65, 11.85, 6.5), [(10.65, 1.12, 986, 585), (11.85, 1.16, 986, 585)]),
        seg("minigame", 11.85, 15.65, NUI_HEIST, lin(11.85, 15.65, 6.4), [(11.85, 1.5, 960, 545), (15.65, 1.42, 960, 545)]),
        seg("devtype", 15.65, 18.0, CAP("build"), [(15.65, 0.2), (18.0, 3.0)], [(15.65, 1.0, 960, 540), (18.0, 1.18, 1100, 600)]),
        _ui["ui_type"], _ui["ui_plan"], _ui["ui_click"], _ui["ui_stream"], _ui["ui_files"], _ui["nui"], _ui["checks"],
        seg("vault", 35.1, 38.0, f"{PROMO}/rpforge-heist-broll.mp4", [(35.1, 1.9), (38.0, 3.95)], [(35.1, 1.0, 960, 540), (38.0, 1.08, 960, 540)]),
        _ui["convert1"], _ui["convert2"], _ui["fix"], _ui["shot"],
        seg("grid", 45.6, 51.5, ("grid", [
            (NUI_HEIST, 8.4, (666, 192, 1253, 892), (80, 70, 520, 620), 45.6),
            (NUI_MDT, 8.0, (205, 140, 1695, 910), (640, 70, 1200, 620), 45.85),
            (NUI_HUD, 7.0, (40, 450, 1900, 725), (80, 720, 1760, 260), 46.1),
        ]), lin(45.6, 51.5, 0.0)),
        seg("cta", 51.2, 60.0, f"{S}/gen/fb_sparks.mp4", lin(51.2, 60.0, 0.2), xin=0.6),
    ]


# ---------------------------------------------------------------------------
class Reader:
    """Sequential frame reader normalised to 1920x1080 @ 30 fps."""

    def __init__(self, path, ss=0.0):
        self.path = path
        self.ss = ss
        self.p = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-ss", f"{ss:.3f}", "-i", path, "-vf",
                                   f"fps={FPS},scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,crop={W}:{H},format=rgb24",
                                   "-f", "rawvideo", "-"], stdout=subprocess.PIPE)
        self.idx = -1
        self.frame = None

    def get(self, src_t):
        want = max(0, int(round((src_t - self.ss) * FPS)))
        while self.idx < want:
            buf = self.p.stdout.read(W * H * 3)
            if len(buf) < W * H * 3:
                break  # end of source: hold the last frame
            self.frame = buf
            self.idx += 1
        if self.frame is None:
            return Image.new("RGB", (W, H), (7, 7, 11))
        return Image.frombuffer("RGB", (W, H), self.frame, "raw", "RGB", 0, 1)


def interp(points, t):
    if t <= points[0][0]:
        return points[0][1:] if len(points[0]) > 2 else points[0][1]
    for (t0, *v0), (t1, *v1) in zip(points, points[1:]):
        if t <= t1:
            p = (t - t0) / (t1 - t0) if t1 > t0 else 1
            return [a + (b - a) * p for a, b in zip(v0, v1)] if len(v0) > 1 else v0[0] + (v1[0] - v0[0]) * p
    last = points[-1]
    return list(last[1:]) if len(last) > 2 else last[1]


def ease(p):
    return p * p * (3 - 2 * p)


def zoom_at(z, t):
    if t <= z[0][0]:
        return z[0][1:]
    for (t0, *a), (t1, *b) in zip(z, z[1:]):
        if t <= t1:
            p = ease((t - t0) / (t1 - t0)) if t1 > t0 else 1
            return [x + (y - x) * p for x, y in zip(a, b)]
    return z[-1][1:]


def rounded_mask(w, h, r):
    from PIL import ImageDraw
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, w - 1, h - 1), r, fill=255)
    return m


def render_grid(sg, t, readers):
    out = Image.new("RGB", (W, H), (10, 9, 14))
    from PIL import ImageDraw
    for k, (path, s0, crop, rect, appear) in enumerate(sg["src"][1]):
        key = f"{sg['name']}_{k}"
        if key not in readers:
            readers[key] = Reader(path, max(0.0, s0 - 0.2))
        im = readers[key].get(s0 + (t - sg["a"]))
        p = min(1.0, max(0.0, (t - appear) / 0.45)); p = ease(p)
        if p <= 0:
            continue
        x, y, w, h = rect
        zoom = 1.0 + 0.04 * (t - sg["a"]) / (sg["b"] - sg["a"])
        cx0, cy0, cx1, cy1 = crop
        cw, ch = (cx1 - cx0) / zoom, (cy1 - cy0) / zoom
        mx, my = (cx0 + cx1) / 2, (cy0 + cy1) / 2
        tile = im.crop((int(mx - cw / 2), int(my - ch / 2), int(mx + cw / 2), int(my + ch / 2))).resize((w, h), Image.LANCZOS)
        sc = 0.94 + 0.06 * p
        tw, th = int(w * sc), int(h * sc)
        tile = tile.resize((tw, th), Image.BICUBIC)
        card = Image.new("RGB", (tw + 4, th + 4), (52, 52, 64))
        card.paste(tile, (2, 2))
        mask = rounded_mask(tw + 4, th + 4, 22)
        if p < 1:
            mask = mask.point(lambda v: int(v * p))
        out.paste(card, (x + (w - tw) // 2 - 2, y + (h - th) // 2 - 2 + int((1 - p) * 24)), mask)
    return out


def render_seg(sg, t, readers):
    if sg["src"] is None:
        return Image.new("RGB", (W, H), (7, 7, 11))
    if isinstance(sg["src"], tuple) and sg["src"][0] == "grid":
        return render_grid(sg, t, readers)
    if sg["name"] not in readers:
        readers[sg["name"]] = Reader(sg["src"], max(0.0, min(v for _, v in sg["map"]) - 0.2))
    r = readers[sg["name"]]
    src_t = interp(sg["map"], t)
    im = r.get(src_t)
    zf, cx, cy = zoom_at(sg["z"], t)
    if abs(zf - 1) < 1e-4 and abs(cx - 960) < .5 and abs(cy - 540) < .5:
        return im
    # keep the crop inside the frame
    if zf >= 1:
        hw, hh = W / 2 / zf, H / 2 / zf
        cx = min(max(cx, hw), W - hw); cy = min(max(cy, hh), H - hh)
    a = 1 / zf
    return im.transform((W, H), Image.AFFINE, (a, 0, cx - 960 * a, 0, a, cy - 540 * a), resample=Image.BICUBIC, fillcolor=(10, 9, 14))


# a crossfade needs the previous shot to keep running underneath it
for _k in range(1, len(EDL)):
    if EDL[_k]["xin"] > 0:
        EDL[_k - 1]["b"] = max(EDL[_k - 1]["b"], EDL[_k]["a"] + EDL[_k]["xin"])
        _m = EDL[_k - 1]["map"]
        if _m[-1][0] < EDL[_k - 1]["b"]:  # extend the time map linearly
            (t0, s0), (t1, s1) = _m[-2], _m[-1]
            sp = (s1 - s0) / (t1 - t0)
            _m.append((EDL[_k - 1]["b"], s1 + sp * (EDL[_k - 1]["b"] - t1)))


OVERLAY = f"{S}/edit/overlay_fb.mov" if MODE == "fallback" else f"{S}/edit/overlay.mov"


def main():
    out = sys.argv[1]
    args = sys.argv[2:]
    t_from = float(args[args.index("--from") + 1]) if "--from" in args else 0.0
    t_to = float(args[args.index("--to") + 1]) if "--to" in args else DUR
    stills = [float(x) for x in args[args.index("--stills") + 1:]] if "--stills" in args else None
    use_ov = "--no-overlay" not in args and os.path.exists(OVERLAY)
    readers = {}
    ov = None
    if use_ov:
        ov = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-ss", f"{t_from}", "-i", OVERLAY,
                               "-f", "rawvideo", "-pix_fmt", "rgba", "-"], stdout=subprocess.PIPE)
    enc = None
    if stills is None:
        enc = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                                "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "slow", "-crf", "15",
                                "-pix_fmt", "yuv420p", "-x264-params", "keyint=60", out], stdin=subprocess.PIPE)
    else:
        os.makedirs(out, exist_ok=True)
    frames = range(int(round(t_from * FPS)), int(round(t_to * FPS)))
    want = None if stills is None else {int(round(s * FPS)) for s in stills}
    for i in frames:
        t = i / FPS
        active = [s for s in EDL if s["a"] <= t < s["b"]]
        cur = active[-1]
        frame = render_seg(cur, t, readers)
        if len(active) > 1 and cur["xin"] > 0 and t < cur["a"] + cur["xin"]:
            prev = render_seg(active[-2], t, readers)
            p = ease((t - cur["a"]) / cur["xin"])
            frame = Image.blend(prev, frame, p)
        # advance readers of segments that are not drawn this frame? (not needed: sources are read lazily)
        if ov is not None:
            buf = ov.stdout.read(W * H * 4)
            if len(buf) == W * H * 4:
                o = Image.frombuffer("RGBA", (W, H), buf, "raw", "RGBA", 0, 1)
                frame = Image.alpha_composite(frame.convert("RGBA"), o).convert("RGB")
        if enc is not None:
            enc.stdin.write(frame.tobytes())
        elif i in want:
            frame.save(f"{out}/f_{t:05.2f}.jpg", quality=90)
        if i % 150 == 0:
            print(f"{t:5.1f}s", flush=True)
    if enc is not None:
        enc.stdin.close(); enc.wait()
    for r in readers.values():
        r.p.kill()
    if ov is not None:
        ov.kill()


if __name__ == "__main__":
    main()
