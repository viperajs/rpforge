import sys, json, soundfile as sf
from kokoro_onnx import Kokoro
S = sys.argv[1]; voice = sys.argv[2]; speed = float(sys.argv[3]); out = sys.argv[4]
k = Kokoro(f"{S}/tts/kokoro-v1.0.onnx", f"{S}/tts/voices-v1.0.bin")
LINES = json.load(open(f"{S}/vo/lines.json"))
res = {}
for key, text in LINES.items():
    samples, sr = k.create(text, voice=voice, speed=speed, lang="en-us")
    sf.write(f"{out}/{key}.wav", samples, sr)
    res[key] = round(len(samples) / sr, 2)
    print(key, res[key], text, flush=True)
print("total", round(sum(res.values()), 2))
