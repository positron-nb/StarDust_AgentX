"""Voice demo (stretch goal): a spoken request -> offline speech-to-text -> ORBIT, word by word.

    python demo/voice_demo.py request.wav                # transcribe a recording
    python demo/voice_demo.py --mic 6                    # record 6 s from the microphone (needs sounddevice)
    python demo/voice_demo.py request.wav --json out.json

Speech-to-text is faster-whisper (Whisper "base" by default, CPU, int8), run with word
timestamps. Each recognised word is handed to ORBIT at the moment the shopper finished saying
it, so the output shows *when* in the utterance ORBIT committed, in seconds before the
shopper stopped speaking. Everything runs offline once the Whisper model is cached.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "starter_kit"))

import evaluate  # noqa: E402  official Tools (search counting)

from orbit.config import OrbitConfig  # noqa: E402
from orbit.pipeline import OrbitAgent  # noqa: E402


def load_audio(path: str, sr: int = 16000):
    """16 kHz mono float32, decoded with the ffmpeg CLI (avoids PyAV version issues);
    falls back to soundfile + linear resampling if ffmpeg is not on PATH."""
    import shutil
    import subprocess

    import numpy as np

    if shutil.which("ffmpeg"):
        raw = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", path, "-ac", "1", "-ar", str(sr),
                              "-f", "f32le", "-"], capture_output=True, check=True).stdout
        return np.frombuffer(raw, dtype=np.float32).copy()
    import soundfile as sf

    x, r = sf.read(path, dtype="float32", always_2d=True)
    x = x.mean(axis=1)
    if r != sr:
        t = np.linspace(0, len(x) / r, int(len(x) * sr / r), endpoint=False)
        x = np.interp(t, np.arange(len(x)) / r, x).astype(np.float32)
    return x


def transcribe(path: str, model_size: str = "base") -> list[tuple[str, float, float]]:
    from faster_whisper import WhisperModel

    from orbit.lexicon import load_lexicon

    # Prime the recogniser with the catalogue's (fictional) brand names, which it cannot know.
    brands = ", ".join(load_lexicon().brands)
    model = WhisperModel(model_size, device="cpu", compute_type="int8")
    segments, _ = model.transcribe(load_audio(path), language="en", word_timestamps=True, beam_size=5,
                                   initial_prompt=f"A shopper asks for a product by colour, brand, size and "
                                                  f"budget in rupees. Brands: {brands}.")
    words = []
    for seg in segments:
        for w in seg.words or []:
            text = w.word.strip()
            if text:
                words.append((text, float(w.start), float(w.end)))
    return words


def record(seconds: float, path: str, sr: int = 16000) -> str:
    import sounddevice as sd
    import soundfile as sf

    print(f"recording {seconds:.0f} s ... speak now")
    audio = sd.rec(int(seconds * sr), samplerate=sr, channels=1, dtype="float32")
    sd.wait()
    sf.write(path, audio, sr)
    return path


def run(words: list[tuple[str, float, float]]) -> dict:
    tools = evaluate.Tools()
    agent = OrbitAgent(tools, config=OrbitConfig(), keep_trace=True)
    agent.start("voice")
    timeline = []
    commit = None
    for text, t0, t1 in words:
        out = agent.observe(text)
        st = agent.trace[-1]
        entry = {"word": text, "start": round(t0, 2), "end": round(t1, 2),
                 "intent": {k: v for k, v in st.state.reported_filters().items() if v is not None},
                 "candidates": None if st.candidates is None else len(st.candidates),
                 "pattern": st.decision.bucket, "p": round(st.decision.probability, 3),
                 "commit": out.get("commit")}
        if out.get("commit") and commit is None:
            commit = entry
        timeline.append(entry)
    final = agent.finish()
    speech_end = words[-1][2] if words else 0.0
    return {
        "transcript": " ".join(w for w, _, _ in words),
        "timeline": timeline,
        "final": final,
        "product": agent.final_product(),
        "searches": agent.orch.searches,
        "commit_word": commit["word"] if commit else None,
        "commit_at_s": commit["end"] if commit else None,
        "speech_end_s": round(speech_end, 2),
        "seconds_before_end": round(speech_end - commit["end"], 2) if commit else 0.0,
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("audio", nargs="?")
    ap.add_argument("--mic", type=float, help="record this many seconds from the microphone")
    ap.add_argument("--model", default="base", help="faster-whisper model size (base, small, ...)")
    ap.add_argument("--json", help="write the timeline here")
    a = ap.parse_args(argv)
    path = a.audio
    if a.mic:
        path = record(a.mic, str(ROOT / "reports" / "voice_mic.wav"))
    if not path:
        ap.error("give an audio file or --mic SECONDS")
    t0 = time.perf_counter()
    words = transcribe(path, a.model)
    stt_s = time.perf_counter() - t0
    res = run(words)
    res["stt_seconds"] = round(stt_s, 2)
    print(f"heard: {res['transcript']}\n")
    for e in res["timeline"]:
        mark = f"  COMMIT {e['commit']}" if e["commit"] else ""
        print(f"  {e['end']:5.2f}s  {e['word']:14} candidates={e['candidates']}  {e['pattern']:12}{mark}")
    p = res["product"] or {}
    print(f"\nfinal answer {res['final']}: {p.get('title', '')}, size {p.get('size') or '-'}, Rs {p.get('price', '')}")
    if res["commit_at_s"] is not None:
        print(f"committed at {res['commit_at_s']:.2f}s, {res['seconds_before_end']:.2f}s before the shopper "
              f"stopped speaking ({res['speech_end_s']:.2f}s)")
    else:
        print("no early commit (the gate waited for the full request)")
    print(f"speech-to-text took {res['stt_seconds']:.1f}s on CPU; searches: {res['searches']}")
    if a.json:
        Path(a.json).write_text(json.dumps(res, indent=2, default=str), encoding="utf-8")


if __name__ == "__main__":
    main()
