"""Write the UI kit's gallery: every base in every layout and every theme, as
a build would ship it — the kit file (ui_kit.kit_css) and the markup each
layout documents (ai/ui_kit/<base>.md), nothing else — and one strip per
theme with each accent it allows. Open the pages in a browser to judge the
kit; nothing here is read by the app.

    python3 tools/render_ui_kit_gallery.py <out dir>

Writes <out dir>/kit.css, one <base>-<layout>-<theme>.html per layout and
theme, one accents-<theme>.html per theme, and index.html.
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
STRIP_STYLE = (".strip{position:fixed;inset:0;display:grid;grid-auto-flow:column;grid-auto-columns:minmax(0,1fr);"
               "gap:1.25rem;padding:2.5rem;align-items:center}.strip>div{min-width:0}.strip .panel{width:100%;animation:none}"
               ".strip .grid{grid-template-columns:1fr 1fr}.strip h2{font-size:1rem}")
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
        markup = f"<style>{STRIP_STYLE}</style><div class=\"strip\">{''.join(cells)}</div>"
        (out / name).write_text(PAGE.format(theme=theme, accent="", title=f"{t.name} accents", backdrop=BACKDROP,
                                            markup=markup), encoding="utf-8")
        written.append(name)
        cards.append(_card(name, f"{t.name}: its own colour and {len(t.accents)} accents"))
    sections.append(f"<h2>Accents</h2><div class=\"grid\">{''.join(cards)}</div>")
    layouts = sum(len(v) for v in ui_kit.VARIANTS.values())
    (out / "index.html").write_text(INDEX.format(version=ui_kit.VERSION, bases=len(ui_kit.BASES), layouts=layouts,
                                                 themes=len(ui_kit.THEMES), sections="\n".join(sections)),
                                    encoding="utf-8")
    return written


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    target = Path(sys.argv[1])
    print(f"{len(write(target))} pages in {target}")
