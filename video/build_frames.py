"""1920x1080 frames for the ORBIT demo video: real dashboard screenshots + designed cards.

    python video/build_frames.py          # needs video/shots/*.png (make_shots.py) and
                                           # video/voice_timeline.json (demo/voice_demo.py --json)

Every number on the cards is read from the project's own outputs (reports/results.json,
reports/calibration_cv.json, reports/ablation_results.json, video/voice_timeline.json).
"""
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

V = Path(__file__).resolve().parent
ROOT = V.parent
W, H = 1920, 1080
F = "C:/Windows/Fonts/"
BG = (15, 17, 21)
PANEL = (23, 26, 33)
LINE = (39, 44, 54)
INK = (232, 234, 239)
MUTED = (154, 163, 178)
BLUE = (124, 155, 255)
GREEN = (95, 211, 154)
AMBER = (242, 179, 91)
RED = (255, 138, 128)
CAPTION_TOP = 930          # burned-in captions live below this line


def font(name, size):
    return ImageFont.truetype(F + name, size)


REG, SEMI, BOLD, MONO = "segoeui.ttf", "seguisb.ttf", "segoeuib.ttf", "consola.ttf"


def background():
    img = Image.new("RGB", (W, H), BG)
    glow = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(glow)
    d.ellipse((-500, 500, 800, 1600), fill=(22, 34, 70))
    d.ellipse((1350, -600, 2500, 420), fill=(18, 52, 40))
    glow = glow.filter(ImageFilter.GaussianBlur(240))
    return Image.blend(img, glow, 0.85)


def text(d, xy, s, f, fill=INK, anchor="la"):
    d.text(xy, s, font=f, fill=fill, anchor=anchor)


def wrap(d, s, f, width):
    words, lines, cur = s.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if d.textlength(t, font=f) <= width:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def para(d, xy, s, f, width, fill=INK, gap=1.35):
    x, y = xy
    for ln in wrap(d, s, f, width):
        text(d, (x, y), ln, f, fill)
        y += int(f.size * gap)
    return y


def chip(d, xy, s, f, fg, bg, pad=(18, 8)):
    x, y = xy
    w = d.textlength(s, font=f)
    d.rounded_rectangle((x, y, x + w + 2 * pad[0], y + f.size + 2 * pad[1]), 14, fill=bg)
    text(d, (x + pad[0], y + pad[1] - 2), s, f, fg)
    return x + w + 2 * pad[0]


def brand(d):
    text(d, (80, 60), "ORBIT Commerce", font(BOLD, 34))
    text(d, (80, 104), "Team StarDust  ·  AgentX Challenge 1: Anticipatory Commerce", font(REG, 24), MUTED)


# ----------------------------------------------------------------------------- data
RESULTS = json.loads((ROOT / "reports" / "results.json").read_text(encoding="utf-8"))
CV = json.loads((ROOT / "reports" / "calibration_cv.json").read_text(encoding="utf-8"))
ABL = json.loads((ROOT / "reports" / "ablation_results.json").read_text(encoding="utf-8"))
VOICE = json.loads((V / "voice_timeline.json").read_text(encoding="utf-8"))
DEV = RESULTS["runs"]["dev"]
HOLD = RESULTS["runs"]["challenge_c_final_holdout"]
VAR = {r["variant"]: r for r in ABL["variants"]["dev"] if "score" in r}
PAT = CV["pattern_table"]


# ----------------------------------------------------------------------------- cards
def card_title():
    im = background()
    d = ImageDraw.Draw(im)
    text(d, (960, 330), "ORBIT Commerce", font(BOLD, 120), anchor="ma")
    text(d, (960, 480), "Online Retrieval with Belief-Informed Intent Tracking", font(SEMI, 44), BLUE, anchor="ma")
    text(d, (960, 580), "Predict early.  Search once.  Commit only when it is safe.", font(REG, 38), INK, anchor="ma")
    text(d, (960, 720), "Team StarDust  ·  TM-B2F0E8953BB", font(SEMI, 34), MUTED, anchor="ma")
    text(d, (960, 770), "IIT Bombay Techfest 2026-27  ·  AgentX Challenge 1: Anticipatory Commerce", font(REG, 30), MUTED, anchor="ma")
    return im


def card_problem():
    im = background()
    d = ImageDraw.Draw(im)
    brand(d)
    text(d, (80, 210), "Guessing early is easy.", font(BOLD, 64))
    text(d, (80, 290), "Knowing when a guess is safe is hard.", font(BOLD, 64), AMBER)
    # the example: unique too early, then a correction
    y = 430
    text(d, (80, y), "A real dev request:", font(SEMI, 30), MUTED)
    words = "I'm looking for yellow dress Mehrin brand size XL.".split()
    x, y = 80, y + 56
    f = font(REG, 40)
    for i, w in enumerate(words):
        col = INK
        if i == len(words) - 1:
            x2 = x + d.textlength(w, font=f)
            d.rounded_rectangle((x - 8, y - 4, x2 + 8, y + 52), 10, fill=(30, 60, 45))
            col = GREEN
        text(d, (x, y), w, f, col)
        x += d.textlength(w + " ", font=f)
    text(d, (x + 10, y), "sorry, I meant M size", font(SEMI, 40), RED)
    text(d, (80, y + 70), "One product already fits at \"XL.\" A commit there would be wrong.", font(REG, 30), MUTED)
    # big number
    d.rounded_rectangle((80, 700, 900, 900), 22, fill=PANEL, outline=LINE, width=2)
    text(d, (120, 712), str(VAR["F-naive"]["wrong_commits"]), font(BOLD, 140), RED)
    text(d, (330, 740), "wrong commits on dev for an agent", font(SEMI, 32))
    text(d, (330, 786), "that commits as soon as one product fits", font(SEMI, 32))
    text(d, (330, 840), "(300 requests, official evaluator)", font(REG, 26), MUTED)
    d.rounded_rectangle((960, 700, 1840, 900), 22, fill=PANEL, outline=LINE, width=2)
    text(d, (1000, 730), "Official score per request", font(SEMI, 32))
    text(d, (1000, 786), "correct early commit:  + 0.6 × share of words saved", font(REG, 30), GREEN)
    text(d, (1000, 836), "every wrong commit:  − 1.0", font(REG, 30), RED)
    return im


def card_pipeline():
    im = background()
    d = ImageDraw.Draw(im)
    brand(d)
    text(d, (80, 200), "How ORBIT works, word by word", font(BOLD, 56))
    boxes = [("Incremental parser", "synonyms, spoken numbers, Hindi, unfinished values"),
             ("Intent ledger", "corrections, negations, late constraints"),
             ("One early search", "complete candidate pool, counted"),
             ("Local refinement", "later words filter the pool"),
             ("Commit gate (PCAG)", "calibrated evidence: commit or wait"),
             ("Final verification", "every constraint re-checked")]
    x0, y0, bw, bh, gap = 80, 360, 270, 300, 36
    for i, (t, sub) in enumerate(boxes):
        x = x0 + i * (bw + gap)
        col = AMBER if "PCAG" in t else BLUE
        d.rounded_rectangle((x, y0, x + bw, y0 + bh), 20, fill=PANEL, outline=col, width=3)
        ty = y0 + 34
        for ln in wrap(d, t, font(BOLD, 34), bw - 40):
            text(d, (x + 22, ty), ln, font(BOLD, 34), col)
            ty += 44
        para(d, (x + 22, ty + 14), sub, font(REG, 27), bw - 44, MUTED)
        if i < len(boxes) - 1:
            ax = x + bw + 4
            d.polygon([(ax, y0 + bh // 2 - 14), (ax + gap - 8, y0 + bh // 2), (ax, y0 + bh // 2 + 14)], fill=MUTED)
    text(d, (80, 730), "Deterministic and offline: no paid API, no LLM, no GPU.", font(SEMI, 36))
    text(d, (80, 790), f"{DEV['orbit']['latency_ms_per_word_mean']:.2f} ms per word  ·  "
                       f"{DEV['orbit']['searches_per_request']:.2f} searches per request on dev", font(REG, 32), MUTED)
    return im


def card_voice_listen():
    im = background()
    d = ImageDraw.Draw(im)
    brand(d)
    text(d, (80, 200), "Voice demo  ·  speech-to-text (stretch goal)", font(BOLD, 56))
    cx, cy = 260, 520
    d.ellipse((cx - 110, cy - 110, cx + 110, cy + 110), outline=BLUE, width=6)
    d.rounded_rectangle((cx - 34, cy - 70, cx + 34, cy + 30), 34, fill=BLUE)
    d.arc((cx - 60, cy - 30, cx + 60, cy + 60), 0, 180, fill=BLUE, width=8)
    d.line((cx, cy + 60, cx, cy + 82), fill=BLUE, width=8)
    text(d, (440, 400), "A shopper speaks:", font(SEMI, 34), MUTED)
    para(d, (440, 460), "\u201cHi, I want black Pacevo running shoes, size nine, under four thousand, for my brother please.\u201d",
         font(SEMI, 52), 1380, INK, 1.3)
    text(d, (440, 760), "Recorded with a Windows system voice; transcribed offline by faster-whisper.", font(REG, 28), MUTED)
    return im


def card_voice_result():
    im = background()
    d = ImageDraw.Draw(im)
    brand(d)
    text(d, (80, 190), "Speech-to-text streams timed words into ORBIT", font(BOLD, 52))
    tl = VOICE["timeline"]
    end = VOICE["speech_end_s"]
    commit_t = VOICE["commit_at_s"]
    x0, x1, y = 120, 1800, 560
    scale = (x1 - x0) / max(end, 0.1)
    d.line((x0, y, x1, y), fill=LINE, width=4)
    for s in range(0, int(end) + 1):
        xs = x0 + s * scale
        d.line((xs, y - 10, xs, y + 10), fill=MUTED, width=2)
        text(d, (xs, y + 18), f"{s} s", font(REG, 22), MUTED, anchor="ma")
    f = font(SEMI, 30)
    prev_right = [0, 0]
    for k, e in enumerate(tl):
        xs = x0 + e["end"] * scale
        row = k % 2
        ty = y - 70 - row * 52
        w = d.textlength(e["word"], font=f)
        tx = xs - w / 2
        col = GREEN if e["commit"] else (INK if e["end"] <= commit_t else MUTED)
        text(d, (tx, ty), e["word"], f, col)
        d.line((xs, ty + 40, xs, y), fill=(60, 66, 80), width=1)
    cxp = x0 + commit_t * scale
    d.line((cxp, y - 14, cxp, y + 80), fill=GREEN, width=4)
    chip(d, (cxp - 250, y + 96), f"COMMIT {VOICE['final']} at {commit_t:.2f} s", font(BOLD, 30), BG, GREEN)
    exp = x0 + end * scale
    d.line((exp, y - 14, exp, y + 80), fill=AMBER, width=3)
    text(d, (exp, y + 160), f"speech ends {end:.2f} s", font(SEMI, 28), AMBER, anchor="ra")
    p = VOICE["product"] or {}
    text(d, (80, 800), f"{VOICE['seconds_before_end']:.2f} s before the shopper stopped speaking  ·  "
                       f"{p.get('title', '')}, size {p.get('size', '')}  ·  {VOICE['searches']} search", font(SEMI, 34))
    text(d, (80, 856), "faster-whisper (base, CPU) with the catalogue's brand names as a prompt; the agent is unchanged.",
         font(REG, 28), MUTED)
    return im


def card_results():
    im = background()
    d = ImageDraw.Draw(im)
    brand(d)
    text(d, (80, 180), "Official evaluator, dev set (300 requests)", font(BOLD, 52))
    o, b = DEV["orbit"], DEV["baseline"]
    rows = [("score", f"{b['score']:.1f}", f"{o['score']:.1f}"),
            ("accuracy", f"{100 * b['accuracy']:.1f}%", f"{100 * o['accuracy']:.0f}%"),
            ("wrong commits", "0", str(o["wrong_commits"])),
            ("searches per request", f"{b['searches']:.2f}", f"{o['searches_per_request']:.2f}"),
            ("earliness", "0%", f"{100 * o['early_share']:.1f}% (best possible {100 * o['oracle_share']:.1f}%)")]
    x, y = 80, 290
    text(d, (x + 470, y), "baseline", font(SEMI, 30), MUTED)
    text(d, (x + 690, y), "ORBIT", font(SEMI, 30), BLUE)
    y += 56
    for k, bv, ov in rows:
        d.line((x, y - 10, x + 1120, y - 10), fill=LINE, width=2)
        text(d, (x, y), k, font(REG, 36))
        text(d, (x + 470, y), bv, font(REG, 36), MUTED)
        text(d, (x + 690, y), ov, font(BOLD, 36), GREEN if k in ("score", "accuracy", "wrong commits") else INK)
        y += 66
    cv = CV["cross_validation_5fold"]["0.93"] if "0.93" in CV["cross_validation_5fold"] else None
    bx = 1260
    d.rounded_rectangle((bx, 270, 1840, 900), 22, fill=PANEL, outline=LINE, width=2)
    text(d, (bx + 36, 296), "Out of sample", font(BOLD, 36))
    yy = 352
    if cv:
        yy = para(d, (bx + 36, yy), f"5-fold cross-validation of the gate: {cv['score']:.1f}, "
                                    f"{cv['wrong_commits']} wrong commits", font(REG, 28), 510)
    yy = para(d, (bx + 36, yy + 16), f"300 synthetic requests with unseen wording, run once: "
                                     f"{HOLD['orbit']['score']:.1f}, {HOLD['orbit']['wrong_commits']} wrong commits",
              font(REG, 28), 510)
    text(d, (bx + 36, yy + 22), "Ablation (dev)", font(BOLD, 32))
    bars = [("naive gate", VAR["F-naive"]), ("ORBIT (PCAG)", VAR["G"])]
    yb = yy + 74
    for name, r in bars:
        wbar = int(380 * r["score"] / 50)
        col = RED if r["wrong_commits"] else GREEN
        d.rounded_rectangle((bx + 36, yb, bx + 36 + wbar, yb + 40), 8, fill=col)
        text(d, (bx + 36, yb + 46), f"{name}: {r['score']:.1f}, {r['wrong_commits']} wrong", font(REG, 26), MUTED)
        yb += 88
    return im


def card_close():
    im = background()
    d = ImageDraw.Draw(im)
    text(d, (960, 300), "ORBIT Commerce", font(BOLD, 96), anchor="ma")
    text(d, (960, 440), "No paid API  ·  no GPU  ·  "
                        f"{DEV['orbit']['latency_ms_per_word_mean']:.2f} ms per word", font(SEMI, 44), BLUE, anchor="ma")
    text(d, (960, 540), "Predicts early, searches once, and commits only when it is safe.", font(REG, 40), anchor="ma")
    text(d, (960, 700), "Team StarDust  ·  TM-B2F0E8953BB", font(SEMI, 34), MUTED, anchor="ma")
    text(d, (960, 750), "Abhishek Kumar Singh  ·  Abhinav Rai  ·  Gaurav Singh Rajpoot  ·  Naman Singh",
         font(REG, 30), MUTED, anchor="ma")
    return im


CARDS = {"title": card_title, "problem": card_problem, "pipeline": card_pipeline,
         "voice_listen": card_voice_listen, "voice_result": card_voice_result,
         "results": card_results, "close": card_close}


def shot_frame(scene):
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    shot = Image.open(V / "shots" / f"{scene['id']}.png").convert("RGB")
    im.paste(shot, (0, 76))
    d.rectangle((0, 0, W, 76), fill=(19, 22, 28))
    x = chip(d, (40, 16), "LIVE DEMO", font(BOLD, 24), BG, BLUE)
    text(d, (x + 22, 20), scene.get("label", ""), font(SEMI, 32))
    return im


def main():
    out = V / "frames"
    out.mkdir(exist_ok=True)
    scenes = json.loads((V / "scenes.json").read_text(encoding="utf-8"))
    for s in scenes:
        im = shot_frame(s) if s["kind"] == "shot" else CARDS[s["card"]]()
        im.save(out / f"{s['id']}.png")
        print("frame", s["id"])


if __name__ == "__main__":
    main()
