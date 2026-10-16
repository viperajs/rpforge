import os
import json, subprocess, sys
S = os.environ.get("PROMO60_WORK", os.path.join(os.path.dirname(os.path.abspath(__file__)), "work"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mix import PLACE  # noqa
TEXT = {  # what is said, spelled for reading
    "L01": "Still writing FiveM scripts by hand?",
    "L02": "3 a.m. Another nil value. Another night your server idea doesn't ship.",
    "L03a": "Heists.", "L03b": "Police MDTs.", "L03c": "Custom HUDs.", "L03d": "Jobs.",
    "L03e": "Every idea is a whole resource someone has to build.",
    "L04": "Now, you just describe it.",
    "L05": "Pick QBCore, ESX or Qbox. Check a free plan. Hit generate, and watch every file get written.",
    "L06": "Client, server, config, SQL. Even the UI.",
    "L07": "Every build is compiled as Lua 5.4 and security-checked before you get it.",
    "L08": "And if a build fails? It's free.",
    "L09": "Convert scripts between frameworks. Fix a broken one from its console error. Rebuild a UI from a screenshot.",
    "L10": "Build the server you've been picturing.",
    "L11": "RP Forge. Describe a FiveM script. Get every file. Start free at rpforge.co.",
}
def dur(line):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                 f"{S}/vo/af_heart/{line}.wav"], capture_output=True, text=True).stdout)
def ts(t):
    h = int(t // 3600); m = int(t % 3600 // 60); s = t % 60
    return f"{h:02d}:{m:02d}:{int(s):02d},{int(round((s - int(s)) * 1000)):03d}"
cues, l3 = [], iter("abcde")
for line, at, cut in PLACE:
    key = line + next(l3) if line == "L03" else line
    d = (cut[1] - cut[0]) if cut else dur(line)
    cues.append((at, at + d, TEXT[key]))
# merge the four one-word montage cues into one readable caption block each (keep as is)
with open(sys.argv[1], "w") as f:
    for i, (a, b, t) in enumerate(cues, 1):
        end = b + 0.15 if i == len(cues) else min(b + 0.15, cues[i][0] - 0.04)
        f.write(f"{i}\n{ts(a)} --> {ts(end)}\n{t}\n\n")
print(len(cues), "cues")
