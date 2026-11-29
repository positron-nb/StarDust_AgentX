"""Screenshots of the real ORBIT dashboard at chosen moments, for the demo video.

    python video/make_shots.py            # reads video/scenes.json, writes video/shots/<scene id>.png

For each "shot" scene the agent is run on the scene's request up to word N (exactly as the live
demo does, through the same step_view), the steps are embedded in a copy of the dashboard page,
and headless Edge/Chrome takes the screenshot. Nothing is mocked: every panel shows the agent's
actual state at that word.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

V = Path(__file__).resolve().parent
ROOT = V.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "starter_kit"))
sys.path.insert(0, str(ROOT / "demo"))

import evaluate  # noqa: E402

from orbit.config import OrbitConfig  # noqa: E402
from orbit.pipeline import OrbitAgent  # noqa: E402
from server import product_view, step_view  # noqa: E402

BROWSERS = [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Google\Chrome\Application\chrome.exe"]
W, H = 1600, 700
SCALE = 1.2      # screenshots come out 1920 x 840


def snapshot(text: str, upto: int | None, finish: bool) -> dict:
    tools = evaluate.Tools()
    agent = OrbitAgent(tools, config=OrbitConfig(), keep_trace=True)
    agent.start("video")
    words = text.split()
    upto = len(words) if upto is None else upto
    steps = []
    for w in words[:upto]:
        ne, ni = len(agent.orch.events), len(agent.orch.invalidations)
        out = agent.observe(w)
        steps.append(step_view(agent, out, ne, ni))
    final = None
    if finish:
        ne = len(agent.orch.events)
        f = agent.finish()
        final = {"final": f, "product": product_view(agent.final_product()), "report": vars(agent.report),
                 "searches": agent.orch.searches, "new_searches": [vars(e) for e in agent.orch.events[ne:]],
                 "commit_word": agent.commit_word,
                 "committed": agent.committed["product_id"] if agent.committed else None}
    return {"info": {"backend": "Official local search (counted by the evaluator's Tools)"},
            "text": text, "steps": steps, "final": final}


def screenshot(snap: dict, out_png: Path) -> None:
    page = (ROOT / "demo" / "static" / "index.html").read_text(encoding="utf-8")
    data = json.dumps(snap, default=str).replace("</", "<\\/")
    page = page.replace("<script>", f"<script>window.__SNAPSHOT__ = {data};</script>\n<script>", 1)
    html = V / "shots" / (out_png.stem + ".html")
    html.write_text(page, encoding="utf-8")
    browser = next((b for b in BROWSERS if Path(b).exists()), None) or shutil.which("msedge") or shutil.which("chrome")
    if not browser:
        sys.exit("no Edge/Chrome found for screenshots")
    subprocess.run([browser, "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--window-size={W},{H}",
                    f"--force-device-scale-factor={SCALE}", "--virtual-time-budget=4000", "--force-color-profile=srgb",
                    "--blink-settings=preferredColorScheme=0", f"--screenshot={out_png}", html.as_uri()],
                   check=True, capture_output=True, timeout=120)


def main():
    scenes = json.loads((V / "scenes.json").read_text(encoding="utf-8"))
    (V / "shots").mkdir(exist_ok=True)
    for s in scenes:
        if s.get("kind") != "shot":
            continue
        snap = snapshot(s["request"], s.get("upto"), s.get("finish", False))
        out = V / "shots" / f"{s['id']}.png"
        screenshot(snap, out)
        last = snap["steps"][-1] if snap["steps"] else {}
        print(f"{s['id']:22} word {len(snap['steps']):2}  candidates={last.get('n_candidates')}  "
              f"decision={'COMMIT' if last.get('committed') else 'WAIT'}  -> {out.name}")


if __name__ == "__main__":
    main()
