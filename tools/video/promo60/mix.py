import os
"""Audio for the 60 s promo: narration + native shot audio + synthesised SFX (+ music bed if present).

usage: mix.py <out.wav>
- VO: Kokoro af_heart lines placed on the timeline (L03 split at its pauses so each
  word lands on its shot).
- Native audio: each AI shot's own sound (Veo/Seedance), trimmed to its slot, low under the VO.
- SFX: overlay.sfx.json via tools/video/sfx.js.
- Music: edit/music.wav if it exists (Buzzy BGM), ducked under the narration.
"""
import json, os, subprocess, sys
S = os.environ.get("PROMO60_WORK", os.path.join(os.path.dirname(os.path.abspath(__file__)), "work"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from edit import EDL  # noqa: E402

VO = f"{S}/vo/af_heart"
MODE = os.getenv("MODE", "ai")
# (line, start on timeline, [optional (cut_from, cut_to) piece within the line])
PLACE = [
    ("L01", 0.25, None),
    ("L02", 3.05, None),
    ("L03", 8.15, (0.00, 0.58)),   # Heists.
    ("L03", 9.25, (0.58, 2.20)),   # Police MDTs.
    ("L03", 10.72, (2.40, 3.30)),  # Custom huds.
    ("L03", 11.92, (3.55, 4.20)),  # Jobs.
    ("L03", 12.80, (4.42, 7.32)),  # Every idea is a whole resource someone has to build.
    ("L04", 15.95, None),
    ("L05", 18.10, None),
    ("L06", 25.40, None),
    ("L07", 29.75, None),
    ("L08", 35.30, None),
    ("L09", 38.30, None),
    ("L10", 46.35, None),
    ("L11", 51.80, None),
]


if MODE == "fallback":  # "Minigames." instead of "Jobs." (the fallback cut shows the vault-hack NUI)
    PLACE = [x for x in PLACE if x[0] != "L03"] + [
        ("fb/L03", 8.15, (0.00, 0.58)), ("fb/L03", 9.25, (0.58, 2.30)), ("fb/L03", 10.72, (2.55, 3.42)),
        ("fb/L03", 11.92, (3.70, 4.38)), ("fb/L03", 12.80, (4.72, 7.55))]
    PLACE.sort(key=lambda x: x[1])


def main():
    out = sys.argv[1]
    inputs, filt, labels = [], [], []
    k = 0
    for line, at, cut in PLACE:
        inputs += ["-i", f"{VO}/{line}.wav" if not line.startswith("fb/") else f"{S}/vo/{line}.wav"]
        tr = f"atrim={cut[0]}:{cut[1]},asetpts=PTS-STARTPTS," if cut else ""
        filt.append(f"[{k}:a]{tr}aresample=48000,aformat=channel_layouts=stereo,"
                    f"afade=t=in:d=0.01,adelay={int(at*1000)}|{int(at*1000)}[v{k}]")
        labels.append(f"[v{k}]"); k += 1
    nvo = len(labels)
    filt.append(f"{''.join(labels)}amix=inputs={nvo}:normalize=0,volume=1.0[vo]")
    # native audio of the AI shots
    nat = []
    for sg in EDL:
        if not sg.get("audio") or not sg["src"] or "/gen/clips/" not in sg["src"]:
            continue
        src_t0 = sg["map"][0][1]
        dur = sg["b"] - sg["a"]
        speed = (sg["map"][-1][1] - sg["map"][0][1]) / (sg["map"][-1][0] - sg["map"][0][0])
        has_audio = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index",
                                    "-of", "csv=p=0", sg["src"]], capture_output=True, text=True).stdout.strip()
        if not has_audio:
            continue
        inputs += ["-i", sg["src"]]
        tempo = f",atempo={speed:.4f}" if abs(speed - 1) > 0.01 else ""
        filt.append(f"[{k}:a]atrim={src_t0}:{src_t0 + dur * speed},asetpts=PTS-STARTPTS{tempo},aresample=48000,"
                    f"aformat=channel_layouts=stereo,afade=t=in:d=0.08,afade=t=out:st={max(0, dur - 0.12)}:d=0.12,"
                    f"volume={sg['audio']},adelay={int(sg['a']*1000)}|{int(sg['a']*1000)}[n{k}]")
        nat.append(f"[n{k}]"); k += 1
    if nat:
        filt.append(f"{''.join(nat)}amix=inputs={len(nat)}:normalize=0,volume=0.55[nat]")
    # SFX
    sfx_wav = f"{S}/edit/sfx.wav"
    inputs += ["-i", sfx_wav]
    filt.append(f"[{k}:a]aresample=48000,aformat=channel_layouts=stereo,volume=0.55[sfx]"); k += 1
    beds = ["[sfx]"] + (["[nat]"] if nat else [])
    music = f"{S}/edit/music.wav"
    if os.path.exists(music):
        inputs += ["-i", music]
        filt.append(f"[{k}:a]aresample=48000,aformat=channel_layouts=stereo,volume=0.32,afade=t=out:st=58.2:d=1.8[mus0]"); k += 1
        filt.append("[vo]asplit=2[vo1][vokey]")
        filt.append("[mus0][vokey]sidechaincompress=threshold=0.03:ratio=6:attack=15:release=320:makeup=1[mus]")
        vo_out = "[vo1]"
        beds.append("[mus]")
    else:
        vo_out = "[vo]"
    filt.append(f"{vo_out}{''.join(beds)}amix=inputs={1 + len(beds)}:normalize=0,"
                f"atrim=0:60,apad=whole_dur=60,loudnorm=I=-14:TP=-1.2:LRA=9,aresample=48000[out]")
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *inputs, "-filter_complex", ";".join(filt),
           "-map", "[out]", "-c:a", "pcm_s16le", out]
    subprocess.run(cmd, check=True)
    print("mixed", out)


if __name__ == "__main__":
    main()
