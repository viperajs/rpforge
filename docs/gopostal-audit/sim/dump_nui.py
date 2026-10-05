"""Run simulated routes and the tablet scenario; save every NUI message the client sent
to sim/out/nui_log.json (gitignored) for replay.js.

Usage (from the repo root): python3 docs/gopostal-audit/sim/dump_nui.py docs/gopostal-audit/improved
"""
import json, sys, os
sys.argv = [sys.argv[0], sys.argv[1]]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run_sim
out = {}
for t in ["Fragile", "Signature", "Express"]:
    sim = run_sim.run(t, "ok")
    msgs = sim.C.nui
    out[t] = [run_sim.to_py(sim.c, msgs[i]) for i in range(1, len(msgs) + 1)]
sim = run_sim.run_tablet()
msgs = sim.C.nui
out["Tablet"] = [run_sim.to_py(sim.c, msgs[i]) for i in range(1, len(msgs) + 1)]
outdir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out")
os.makedirs(outdir, exist_ok=True)
json.dump(out, open(os.path.join(outdir, "nui_log.json"), "w"))
print({k: len(v) for k, v in out.items()})
