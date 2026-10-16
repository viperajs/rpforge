"""frames.json (CDP screencast) -> CFR 30fps mp4 at 2880x1620 (or given size)."""
import json, subprocess, sys
d = sys.argv[1]; out = sys.argv[2]
meta = json.load(open(f"{d}/frames.json"))
fr = meta["frames"]
lines = []
for i, (ts, path) in enumerate(fr):
    dur = (fr[i + 1][0] - ts) if i + 1 < len(fr) else 0.5
    lines.append(f"file '{path}'\nduration {max(dur, 0.001):.4f}")
lines.append(f"file '{fr[-1][1]}'")
open(f"{d}/concat.txt", "w").write("\n".join(lines) + "\n")
subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", f"{d}/concat.txt",
                "-vf", "fps=30,format=yuv420p", "-c:v", "libx264", "-preset", "medium", "-crf", "14", out], check=True)
t0 = fr[0][0]
print("duration", fr[-1][0] - t0)
import time
for k, v in meta["marks"].items():
    print(k, round(v - t0, 2))
