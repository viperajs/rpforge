"""Write the UI kit's gallery: every base in every layout and every theme, as
a build would ship it — the kit file (ui_kit.kit_css) and the markup each
layout documents (ai/ui_kit/<base>.md), nothing else — and one strip per
theme with each accent it allows. Open the pages in a browser to judge the
kit; nothing here is read by the app.

    python3 tools/render_ui_kit_gallery.py <out dir>

Writes <out dir>/kit.css, one <base>-<layout>-<theme>.html per layout and
theme, one accents-<theme>.html per theme, and index.html.

    python3 tools/render_ui_kit_gallery.py <out dir> --sheets <png dir>

also writes the contact sheets the design review judges (docs/design-variety/):
one PNG per base (a tile per layout and theme, each a 1920x1080 page scaled
down and labelled theme · layout), accents.png (every theme's strip), states.png
(the parts in every state, at rest and hovered, pressed and keyboard-focused)
and resolutions.png (a few looks at 1280x720, 1920x1080, 2560x1080 and
3440x1440), and prints every page that overflows at any of those sizes.
Needs a Python with Playwright and its Chromium (the system python3 here, as
for tests/manual_pay_checkout.py).
"""
import html
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import ui_kit  # noqa: E402

BACKDROP = ("html{background:radial-gradient(120% 90% at 30% 20%,#6f7f8f 0%,#3a444f 45%,#161b21 100%) fixed !important}"
            "body{pointer-events:auto}")
PAGE = """<!DOCTYPE html>
<html lang="en" data-theme="{theme}"{accent}>
<head>
<meta charset="UTF-8">
<title>{title}</title>
<link rel="stylesheet" href="kit.css">
<style>{backdrop}</style>
</head>
<body>
{markup}
</body>
</html>
"""
# One theme's accents side by side: the accent attribute works on any
# element, so each column is a small menu in one accent.
# One row up to eight, else two rows, so a theme with ten accents fits.
STRIP_STYLE = (".strip{position:fixed;inset:0;display:grid;grid-template-columns:repeat(6,minmax(0,14rem));"
               "justify-content:center;align-content:center;gap:1.25rem;padding:2rem}.strip>div{min-width:0}"
               ".strip .panel{width:100%;animation:none}.strip .grid{grid-template-columns:1fr 1fr}"
               ".strip h2{font-size:1rem}")
STRIP_CELL = """<div data-theme="{theme}"{accent} data-layout="grid">
  <section class="panel">
    <header class="panel-head"><span class="panel-ico"><i class="ico ico-cart"></i></span><div class="panel-title"><small class="over over--accent">{label}</small><h2>Store</h2></div></header>
    <nav class="tabs"><button class="tab is-active">All<b>4</b></button><button class="tab">Food</button></nav>
    <div class="panel-body"><div class="grid">
      <article class="item is-selected"><span class="item-ico"><i class="ico ico-drop"></i></span><b>Water</b><small>Thirst</small><div class="item-foot"><span class="price">$3</span></div></article>
      <article class="item"><span class="item-ico"><i class="ico ico-burger"></i></span><b>Sandwich</b><small>Hunger</small><div class="item-foot"><span class="price">$8</span></div></article>
    </div></div>
    <footer class="panel-foot"><span class="pill pill--accent">New</span><button class="btn btn--primary"><i class="ico ico-check"></i>Pay $11</button></footer>
  </section>
</div>"""
INDEX = """<!DOCTYPE html>
<html lang="en"><head><meta charset="UTF-8"><title>RP Forge UI kit</title>
<style>
body{{margin:0;padding:32px 40px 60px;background:#0d0f14;color:#e9ecf5;font:15px/1.5 system-ui,sans-serif}}
h1{{margin:0 0 4px;font-size:26px}} h2{{margin:44px 0 6px;font-size:18px}} h3{{margin:26px 0 4px;font-size:15px;color:#c7cde0}}
p{{margin:0 0 16px;color:#98a0b5;max-width:70ch}}
.grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(420px,1fr));gap:18px}}
a{{color:#e9ecf5;text-decoration:none;font-weight:600}}
.shot{{position:relative;aspect-ratio:16/9;margin-top:8px;border:1px solid #262b3a;border-radius:8px;overflow:hidden;background:#000}}
iframe{{position:absolute;left:0;top:0;width:1920px;height:1080px;border:0;transform-origin:0 0;pointer-events:none}}
</style></head><body>
<h1>RP Forge UI kit {version}</h1>
<p>The ready-made look a generated UI starts from: {bases} bases in {layouts} layouts, {themes} themes and their accents. Each frame is the kit file and the markup the build is told to write, with sample values. Click a title to open it full size.</p>
{sections}
<script>
function fit(){{document.querySelectorAll('.shot').forEach(function(s){{s.firstElementChild.style.transform='scale('+s.clientWidth/1920+')';}});}}
addEventListener('resize',fit);fit();
</script>
</body></html>
"""


def page_name(base: str, layout: str, theme: str) -> str:
    return f"{base}-{layout}-{theme}.html"


def _card(name: str, label: str) -> str:
    return (f'<div><a href="{name}" target="_blank">{html.escape(label)}</a>'
            f'<div class="shot"><iframe src="{name}" loading="lazy"></iframe></div></div>')


def write(out: Path) -> "list[str]":
    out.mkdir(parents=True, exist_ok=True)
    (out / ui_kit.KIT_NAME).write_text(ui_kit.kit_css(), encoding="utf-8")
    written, sections = [], []
    for base in ui_kit.BASES:
        parts = [f"<h2>{html.escape(ui_kit.BASES[base].name)}: {html.escape(ui_kit.BASES[base].use)}</h2>"]
        for layout, markup in ui_kit.samples(base):
            variant = ui_kit.VARIANTS[base][layout]
            cards = []
            for theme in ui_kit.THEMES:
                name = page_name(base, layout, theme)
                title = f"{ui_kit.THEMES[theme].name} · {variant.name}"
                (out / name).write_text(PAGE.format(theme=theme, accent="", title=title, backdrop=BACKDROP,
                                                    markup=markup), encoding="utf-8")
                written.append(name)
                cards.append(_card(name, title))
            parts.append(f"<h3>{html.escape(variant.name)}: {html.escape(variant.look)}</h3>"
                         f"<div class=\"grid\">{''.join(cards)}</div>")
        sections.append("".join(parts))
    cards = []
    for theme, t in ui_kit.THEMES.items():
        cells = [STRIP_CELL.format(theme=theme, accent="", label=f"{t.name} · own")]
        cells += [STRIP_CELL.format(theme=theme, accent=f' data-accent="{a}"', label=f"{ui_kit.ACCENTS[a].name}")
                  for a in t.accents]
        name = f"accents-{theme}.html"
        cols = len(cells) if len(cells) <= 8 else -(-len(cells) // 2)
        style = STRIP_STYLE.replace("repeat(6,", f"repeat({cols},")
        markup = f"<style>{style}</style><div class=\"strip\">{''.join(cells)}</div>"
        (out / name).write_text(PAGE.format(theme=theme, accent="", title=f"{t.name} accents", backdrop=BACKDROP,
                                            markup=markup), encoding="utf-8")
        written.append(name)
        cards.append(_card(name, f"{t.name}: its own colour and {len(t.accents)} accents" if t.accents else f"{t.name}: its own colour only"))
    sections.append(f"<h2>Accents</h2><div class=\"grid\">{''.join(cards)}</div>")
    layouts = sum(len(v) for v in ui_kit.VARIANTS.values())
    (out / "index.html").write_text(INDEX.format(version=ui_kit.VERSION, bases=len(ui_kit.BASES), layouts=layouts,
                                                 themes=len(ui_kit.THEMES), sections="\n".join(sections)),
                                    encoding="utf-8")
    return written


# ─── Contact sheets ───────────────────────────────────────────────────────────

SIZES = ((1280, 720), (1920, 1080), (2560, 1080), (3440, 1440))
# A few looks across the bases for the resolution sheet.
RESOLUTION_LOOKS = (("panel", "grid", "minimal"), ("panel", "drawer", "paper"), ("panel", "dashboard", "department"),
                    ("hud", "bars", "tactical"), ("hud", "strip", "carbon"), ("app", "mdt", "department"),
                    ("app", "window", "terminal"))
# The parts in every state a page draws: one panel of them per theme.
STATES = """<style>.states{position:fixed;left:3rem;top:3rem;width:62rem}.states .panel{width:100%;animation:none}
.states .grid{grid-template-columns:repeat(4,minmax(0,1fr))}.states .row-set{display:flex;gap:.6rem;flex-wrap:wrap;align-items:center}
.states .cols{display:grid;grid-template-columns:1fr 1fr;gap:1rem;align-items:start}</style>
<div class="states" data-layout="grid"><section class="panel">
  <header class="panel-head"><span class="panel-ico"><i class="ico ico-cart"></i></span><div class="panel-title"><small class="over over--accent">Every state</small><h2>Grove Street Store</h2></div>
  <div class="balance"><small class="over">Cash</small><b>$12,450</b></div><button class="btn-x" aria-label="Close"><i class="ico ico-x"></i></button></header>
  <nav class="tabs"><button class="tab is-active">All<b>12</b></button><button class="tab">Food</button><button class="tab" disabled>Locked</button></nav>
  <div class="panel-body">
    <div class="grid">
      <article class="item"><span class="item-ico"><i class="ico ico-burger"></i></span><b>Sandwich</b><small>At rest</small><div class="item-foot"><span class="price">$8</span><button class="btn btn--sm">Add</button></div></article>
      <article class="item is-selected"><span class="item-ico"><i class="ico ico-drop"></i></span><b>Water</b><small>Selected</small><div class="item-foot"><span class="price">$3</span><div class="stepper"><button>−</button><output>2</output><button>+</button></div></div></article>
      <article class="item is-locked"><span class="pill pill--bad">Sold out</span><span class="item-ico"><i class="ico ico-cross"></i></span><b>Heavy-duty repair kit for engines</b><small>Locked, long name</small><div class="item-foot"><span class="price">$250</span><button class="btn btn--sm" disabled>Add</button></div></article>
      <article class="item is-loading"></article>
    </div>
    <div class="cols">
      <div class="list">
        <div class="row is-selected"><span class="row-ico"><i class="ico ico-car"></i></span><div class="row-main"><b>Sultan RS</b><small><span class="plate">ESG 1001</span></small></div><span class="pill pill--ok">Stored</span></div>
        <div class="row"><span class="row-ico"><i class="ico ico-car"></i></span><div class="row-main"><b>Declasse Vigero ZX Convertible</b><small>Impounded</small></div><span class="pill pill--bad">Impound</span></div>
        <div class="row is-loading"></div>
        <div class="empty"><i class="ico ico-box"></i>Nothing in Favourites yet</div>
      </div>
      <div class="form">
        <label class="field"><span>Amount</span><input class="input" id="focus-input" value="2500"></label>
        <label class="field is-error"><span>Plate</span><input class="input" value="ESG 10O1!"><small class="field-msg">Letters and numbers only</small></label>
        <div class="seg"><button>Cash</button><button class="is-active">Bank</button></div>
        <p class="alert is-error"><i class="ico ico-warn"></i>Not enough cash. Pay by bank.</p>
        <p class="alert is-ok"><i class="ico ico-check"></i>Paid $14.</p>
      </div>
    </div>
  </div>
  <footer class="panel-foot"><div class="row-set" id="buttons">
    <button class="btn btn--primary" id="state-primary"><i class="ico ico-check"></i>Pay $14</button>
    <button class="btn" id="state-focus">Add to cart</button><button class="btn btn--danger">Remove</button>
    <button class="btn btn--ghost">Cancel</button><button class="btn" disabled>Disabled</button>
    <button class="btn is-loading">Loading</button></div></footer>
</section></div>"""
SHEET = """<!DOCTYPE html><html><head><meta charset="UTF-8"><style>
body{{margin:0;padding:24px;background:#0d0f14;color:#e9ecf5;font:13px/1.35 system-ui,sans-serif}}
h1{{margin:0 0 14px;font-size:22px}} .rows{{display:grid;gap:14px}}
.row{{display:grid;grid-template-columns:{cols};gap:10px;align-items:start}}
.row > b{{font-size:13px;color:#c7cde0;align-self:center}} figure{{margin:0}} img{{display:block;width:100%;border:1px solid #262b3a}}
figcaption{{margin-top:3px;color:#98a0b5;font-size:11px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}
</style></head><body><h1>{title}</h1><div class="rows">{rows}</div></body></html>"""
FINISH = "document.getAnimations().forEach(a => { try { a.finish(); } catch (e) { a.cancel(); } })"
OVERFLOW = """() => {
  const W = innerWidth, H = innerHeight, out = [];
  const clipped = el => { for (let p = el.parentElement; p && p !== document.body; p = p.parentElement) {
    const o = getComputedStyle(p); if (o.overflowX !== 'visible' || o.overflowY !== 'visible') return true; } return false; };
  for (const el of document.querySelectorAll('body *')) {
    const cs = getComputedStyle(el);
    if (cs.display === 'none' || cs.visibility === 'hidden' || el.closest('[hidden]') || el.tagName === 'STYLE') continue;
    const r = el.getBoundingClientRect();
    if (!r.width || !r.height) continue;
    const name = el.tagName.toLowerCase() + (el.id ? '#' + el.id : '') + (el.className && el.className.baseVal === undefined ? '.' + String(el.className).trim().split(/\\s+/).join('.') : '');
    if ((r.left < -1 || r.top < -1 || r.right > W + 1 || r.bottom > H + 1) && !clipped(el)) out.push('outside ' + name);
    if (cs.overflowX !== 'visible' || clipped(el)) continue;
    for (const n of el.childNodes) {
      if (n.nodeType !== 3 || !n.textContent.trim()) continue;
      const range = document.createRange(); range.selectNodeContents(n);
      const t = range.getBoundingClientRect();
      if (t.width && (t.left < r.left - 1 || t.right > r.right + 1)) { out.push('text spills ' + name); break; }
    }
  }
  return [...new Set(out)].slice(0, 6);
}"""


def _sheet(path: Path, title: str, rows: "list[str]", cols: str, page, width: int = 1600) -> None:
    html_path = path.with_suffix(".sheet.html")
    html_path.write_text(SHEET.format(title=html.escape(title), rows="".join(rows), cols=cols), encoding="utf-8")
    page.set_viewport_size({"width": width, "height": 900})
    page.goto(html_path.as_uri())
    page.wait_for_load_state("load")
    page.screenshot(path=str(path), full_page=True)
    html_path.unlink()


def _fig(src: Path, caption: str) -> str:
    return f'<figure><img src="{src.as_uri()}"><figcaption>{html.escape(caption)}</figcaption></figure>'


def sheets(gallery: Path, out: Path) -> "list[str]":
    """Write the contact sheets from a written gallery; returns what overflows."""
    from playwright.sync_api import sync_playwright
    out.mkdir(parents=True, exist_ok=True)
    tiles = gallery / "tiles"
    tiles.mkdir(exist_ok=True)
    problems: "list[str]" = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1920, "height": 1080})

        def shoot(name: str, png: Path, size=(1920, 1080), clip=None) -> None:
            page.set_viewport_size({"width": size[0], "height": size[1]})
            page.goto((gallery / name).as_uri())
            page.wait_for_load_state("load")
            page.evaluate("document.fonts.ready")
            page.evaluate(FINISH)
            page.screenshot(path=str(png), clip=clip, type="jpeg", quality=88)

        for base in ui_kit.BASES:
            rows = []
            for layout, variant in ui_kit.VARIANTS[base].items():
                figs = []
                for theme, t in ui_kit.THEMES.items():
                    name = page_name(base, layout, theme)
                    shoot(name, tiles / name.replace(".html", ".jpg"))
                    figs.append(_fig(tiles / name.replace(".html", ".jpg"), f"{t.name} · {variant.name}"))
                rows.append(f'<div class="row"><b>{html.escape(variant.name)}</b>{"".join(figs)}</div>')
            _sheet(out / f"{base}.png", f"{ui_kit.BASES[base].name}: every layout in every theme", rows,
                   f"90px repeat({len(ui_kit.THEMES)}, 1fr)", page, width=150 + 330 * len(ui_kit.THEMES))
        figs = []
        for theme, t in ui_kit.THEMES.items():
            name = f"accents-{theme}.html"
            shoot(name, tiles / name.replace(".html", ".jpg"))
            figs.append(_fig(tiles / name.replace(".html", ".jpg"), (f"{t.name}: own colour, then {', '.join(t.accents)}" if t.accents else f"{t.name}: its own colour only")))
        rows = [f'<div class="row">{"".join(figs[i:i + 3])}</div>' for i in range(0, len(figs), 3)]
        _sheet(out / "accents.png", "Every theme's own colour and the accents it allows", rows, "repeat(3, 1fr)", page,
               width=2600)

        rows = []
        for theme, t in ui_kit.THEMES.items():
            name = f"states-{theme}.html"
            (gallery / name).write_text(PAGE.format(theme=theme, accent="", title=f"{t.name} states",
                                                    backdrop=BACKDROP, markup=STATES), encoding="utf-8")
            shoot(name, tiles / f"states-{theme}.jpg")
            box = page.locator("#buttons").bounding_box()
            clip = {"x": box["x"] - 12, "y": box["y"] - 12, "width": box["width"] + 24, "height": box["height"] + 24}
            figs = [_fig(tiles / f"states-{theme}.jpg", f"{t.name}: at rest")]
            for state in ("hover", "pressed", "focus"):
                png = tiles / f"states-{theme}-{state}.jpg"
                if state == "focus":
                    page.focus("#state-primary")         # the button before it: Tab is a keyboard focus
                    page.keyboard.press("Tab")
                else:
                    target = page.locator("#state-primary").bounding_box()
                    page.mouse.move(target["x"] + target["width"] / 2, target["y"] + target["height"] / 2)
                    if state == "pressed":
                        page.mouse.down()
                page.wait_for_timeout(260)
                page.screenshot(path=str(png), clip=clip, type="jpeg", quality=90)
                if state == "pressed":
                    page.mouse.up()
                page.mouse.move(1, 1)
                figs.append(_fig(png, {"hover": "Pay hovered", "pressed": "Pay pressed",
                                                       "focus": "Add to cart keyboard-focused"}[state]))
            rows.append(f'<div class="row"><b>{html.escape(t.name)}</b>{figs[0]}<div>{"".join(figs[1:])}</div></div>')
        _sheet(out / "states.png", "Every state: selected, locked, loading, empty, error, disabled; hover, pressed, focus",
               rows, "110px 2fr 1fr", page, width=2000)

        rows = []
        for base, layout, theme in RESOLUTION_LOOKS:
            name = page_name(base, layout, theme)
            figs = []
            for w, h in SIZES:
                png = tiles / f"{w}x{h}-{name.replace('.html', '.jpg')}"
                shoot(name, png, (w, h))
                figs.append(_fig(png, f"{w}×{h}"))
            label = f"{ui_kit.THEMES[theme].name} · {ui_kit.VARIANTS[base][layout].name}"
            rows.append(f'<div class="row"><b>{html.escape(label)}</b>{"".join(figs)}</div>')
        _sheet(out / "resolutions.png", "A few looks at 1280×720, 1920×1080, 2560×1080 and 3440×1440", rows,
               "150px 1280fr 1920fr 2560fr 3440fr", page, width=3000)

        for base in ui_kit.BASES:
            for layout in ui_kit.VARIANTS[base]:
                for theme in ui_kit.THEMES:
                    name = page_name(base, layout, theme)
                    for w, h in SIZES:
                        page.set_viewport_size({"width": w, "height": h})
                        page.goto((gallery / name).as_uri())
                        page.evaluate(FINISH)
                        found = page.evaluate(OVERFLOW)
                        if found:
                            problems.append(f"{name} {w}x{h}: {'; '.join(found)}")
        browser.close()
    return problems


if __name__ == "__main__":
    args = sys.argv[1:]
    if len(args) not in (1, 3) or (len(args) == 3 and args[1] != "--sheets"):
        sys.exit(__doc__)
    target = Path(args[0])
    print(f"{len(write(target))} pages in {target}")
    if len(args) == 3:
        found = sheets(target, Path(args[2]))
        print(f"contact sheets in {args[2]}; {len(found)} page/size pairs overflow")
        for line in found:
            print("  " + line)
