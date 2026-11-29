"""Narrate the ORBIT demo video with Kokoro-82M (open source, Apache-2.0), one clip per scene.

Adapted from Team StarDust's earlier video tooling. Run it with the Python environment that has
`kokoro` installed (the agent itself does not need it):

    HF_HUB_OFFLINE=1 <tts-env>/python video/tts_kokoro.py [voice] [speed]

Writes video/audio/<scene id>.wav (24 kHz, 16-bit), video/audio/timing.json (word timings for
captions) and video/audio/phonemes.txt. Scenes marked "audio": "external" (the recorded shopper)
are skipped.
"""
import json
import os
import re
import sys
import warnings

warnings.filterwarnings("ignore")
import numpy as np
import soundfile as sf
from kokoro import KPipeline

V = os.path.dirname(os.path.abspath(__file__))
VOICE = sys.argv[1] if len(sys.argv) > 1 else "af_heart"
SPEED = float(sys.argv[2]) if len(sys.argv) > 2 else 1.0
OUT = os.path.join(V, "audio")
SR = 24000
os.makedirs(OUT, exist_ok=True)

# Spoken-only fixes; captions keep the original wording.
SUBS = [
    (r"\bORBIT\b", "Orbit"),
    (r"\bXL\b", "[XL](/ˌɛksˈɛl/)"),
    (r"\bM size\b", "[M](/ˈɛm/) size"),
    (r"\bsize M\b", "size [M](/ˈɛm/)"),
    (r"\b0\.84\b", "zero point eight four"),
    (r"\b0\.78\b", "zero point seven eight"),
    (r"\b1\.07\b", "one point oh seven"),
    (r"\b45\.6\b", "forty five point six"),
    (r"\b47\.6\b", "forty seven point six"),
]


def speakable(t):
    for a, b in SUBS:
        t = re.sub(a, b, t)
    return t


pipe = KPipeline(lang_code="a", repo_id="hexgrad/Kokoro-82M")
scenes = json.load(open(os.path.join(V, "scenes.json"), encoding="utf-8"))
timing_path = os.path.join(OUT, "timing.json")
timing = json.load(open(timing_path, encoding="utf-8")) if os.path.exists(timing_path) else {}
log, total = [], 0.0
for s in scenes:
    if s.get("audio") == "external":
        continue
    audio, words, off = [], [], 0.0
    for r in pipe(speakable(s["say"]), voice=VOICE, speed=SPEED):
        a = r.audio.detach().cpu().numpy() if hasattr(r.audio, "detach") else np.asarray(r.audio)
        for tk in r.tokens or []:
            if tk.start_ts is not None and tk.end_ts is not None and re.search(r"[0-9A-Za-z]", tk.text):
                words.append([tk.text, off + tk.start_ts, off + tk.end_ts])
        log.append(f"{s['id']}: {r.phonemes}")
        audio.append(a)
        off += len(a) / SR
    x = np.concatenate(audio).astype(np.float32)
    loud = np.flatnonzero(np.abs(x) > 0.004)
    a0 = max(0, loud[0] - int(0.04 * SR))
    a1 = min(len(x), loud[-1] + int(0.04 * SR))
    x = x[a0:a1]
    shift = a0 / SR
    timing[s["id"]] = [[w, round(st - shift, 3), round(en - shift, 3)] for w, st, en in words]
    sf.write(os.path.join(OUT, s["id"] + ".wav"), x, SR, subtype="PCM_16")
    total += len(x) / SR
    print(f"{s['id']:22s} {len(x) / SR:6.2f}s  {len(words)} words")

json.dump(timing, open(timing_path, "w", encoding="utf-8"), indent=1)
open(os.path.join(OUT, "phonemes.txt"), "w", encoding="utf-8").write("\n".join(log) + "\n")
print(f"voice {VOICE} speed {SPEED}: narration {total:.1f}s")
