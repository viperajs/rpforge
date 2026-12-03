"""Write the UI kit's gallery: every base in every theme, as a build would
ship it — the kit file (ui_kit.kit_css) and the markup each base documents
(ai/ui_kit/<base>.md), nothing else. Open the pages in a browser to judge the
kit; nothing here is read by the app.

    python3 tools/render_ui_kit_gallery.py <out dir>

Writes <out dir>/kit.css, one <base><n>-<theme>.html per sample and theme, and index.html.
"""
import html
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import ui_kit  # noqa: E402

BACKDROP = ("html{background:radial-gradient(120% 90% at 30% 20%,#6f7f8f 0%,#3a444f 45%,#161b21 100%) fixed !important}"
            "body{pointer-events:auto}")
PAGE = """<!DOCTYPE html>
<html lang="en" data-theme="{theme}">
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
INDEX = """<!DOCTYPE html>
<html lang="en"><head><meta charset="UTF-8"><title>RP Forge UI kit</title>
<style>
body{{margin:0;padding:32px 40px 60px;background:#0d0f14;color:#e9ecf5;font:15px/1.5 system-ui,sans-serif}}
h1{{margin:0 0 4px;font-size:26px}} h2{{margin:44px 0 6px;font-size:18px}} p{{margin:0 0 16px;color:#98a0b5;max-width:70ch}}
.grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(520px,1fr));gap:22px}}
a{{color:#e9ecf5;text-decoration:none;font-weight:600}}
.shot{{position:relative;aspect-ratio:16/9;margin-top:8px;border:1px solid #262b3a;border-radius:8px;overflow:hidden;background:#000}}
iframe{{position:absolute;left:0;top:0;width:1920px;height:1080px;border:0;transform-origin:0 0;pointer-events:none}}
</style></head><body>
<h1>RP Forge UI kit</h1>
<p>The ready-made look a generated UI starts from: three bases, six themes. Each frame is the kit file and the markup the build is told to write, with sample values. Click a title to open it full size.</p>
{sections}
<script>
function fit(){{document.querySelectorAll('.shot').forEach(function(s){{s.firstElementChild.style.transform='scale('+s.clientWidth/1920+')';}});}}
addEventListener('resize',fit);fit();
</script>
</body></html>
"""


def write(out: Path) -> "list[str]":
    out.mkdir(parents=True, exist_ok=True)
    (out / ui_kit.KIT_NAME).write_text(ui_kit.kit_css(), encoding="utf-8")
    written, sections = [], []
    for base in ui_kit.BASES:
        cards = []
        for number, markup in enumerate(ui_kit.samples(base), 1):
            for theme in ui_kit.THEMES:
                name = f"{base}{number}-{theme}.html"
                title = f"{ui_kit.BASES[base].name} - {ui_kit.THEMES[theme].name}"
                (out / name).write_text(PAGE.format(theme=theme, title=title, backdrop=BACKDROP, markup=markup),
                                        encoding="utf-8")
                written.append(name)
                cards.append(f'<div><a href="{name}" target="_blank">{html.escape(ui_kit.THEMES[theme].name)}</a>'
                             f'<div class="shot"><iframe src="{name}" loading="lazy"></iframe></div></div>')
        heading = f"{ui_kit.BASES[base].name}: {ui_kit.BASES[base].use}"
        sections.append(f"<h2>{html.escape(heading)}</h2><div class=\"grid\">{''.join(cards)}</div>")
    (out / "index.html").write_text(INDEX.format(sections="\n".join(sections)), encoding="utf-8")
    return written


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    target = Path(sys.argv[1])
    print(f"{len(write(target))} pages in {target}")
