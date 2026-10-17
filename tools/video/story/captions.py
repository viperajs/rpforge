"""Burned-in Shorts captions (ASS) from the narration timings.

usage: captions.py <timings.json> <out.ass> [font family]

Each narration line is split into 1-3 word chunks (never across punctuation),
each chunk shown for a share of the line's real speech time proportional to
its length, popping in at 85% -> 100%. Keywords turn yellow.
"""
import json
import re
import sys

timings_path, out_path = sys.argv[1:3]
font = sys.argv[3] if len(sys.argv) > 3 else "Montserrat"
KEY = {"billion", "dollars", "hacking", "server", "five", "hundred", "believe", "one", "number",
       "supercar", "dead", "idea", "fix", "never", "trust", "price", "rp", "forge", "exactly", "otherwise"}

head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,{font},96,&H00FFFFFF,&H00FFFFFF,&H00000000,&H96000000,1,0,0,0,100,100,0,0,1,8,4,5,60,60,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def ts(t):
    t = max(0.0, t)
    h, m, s = int(t // 3600), int(t % 3600 // 60), t % 60
    return f"{h}:{m:02d}:{s:05.2f}"


# Words that lean on the next one: a caption never ends on them.
LEAN = {"a", "an", "the", "in", "of", "for", "to", "one", "every", "your", "no", "five", "gta", "rp", "it"}


def tokens(text):
    """Words, with every leaning word glued to the word after it ("the server", "GTA RP")."""
    out, held = [], []
    for w in text.split():
        held.append(w)
        if re.sub(r"[^a-z]", "", w.lower()) in LEAN and not re.search(r"[,.?!:;]$", w):
            continue
        out.append(held)
        held = []
    if held:
        out.append(held)
    return out


def chunks(text):
    """Chunks of <= 3 words that never split a glued token, cut after a clause ends."""
    out, cur = [], []
    for tok in tokens(text):
        if cur and len(cur) + len(tok) > 3:
            out.append(cur)
            cur = []
        cur += tok
        if re.search(r"[,.?!:;]$", tok[-1]):
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    return out


def word_markup(w):
    bare = re.sub(r"[^A-Za-z0-9']", "", w).lower()
    shown = w.upper().rstrip(".,;:")  # punctuation reads as noise in a 2-word caption
    return "{\\c&H00D4FF&}" + shown + "{\\c&HFFFFFF&}" if bare in KEY else shown


data = json.load(open(timings_path))
lines = data["lines"]
events = []
for i, ln in enumerate(lines):
    cs = chunks(ln["text"])
    weights = [sum(len(w) for w in c) + 2 for c in cs]
    total, t = sum(weights), ln["start"]
    span = ln["end"] - ln["start"]
    nxt = lines[i + 1]["start"] if i + 1 < len(lines) else data["duration"]
    for j, (c, wgt) in enumerate(zip(cs, weights)):
        dur = span * wgt / total
        end = t + dur if j < len(cs) - 1 else min(nxt, ln["end"] + 0.3)
        text = " ".join(word_markup(w) for w in c)
        events.append(f"Dialogue: 0,{ts(t)},{ts(end)},Cap,,0,0,0,,"
                      "{\\pos(540,1180)\\fscx85\\fscy85\\t(0,90,\\fscx100\\fscy100)}" + text)
        t += dur

open(out_path, "w").write(head + "\n".join(events) + "\n")
print(f"{out_path}: {len(events)} captions over {data['duration']}s")
