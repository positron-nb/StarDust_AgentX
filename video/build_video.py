"""Assemble the ORBIT demo video (adapted from Team StarDust's earlier video tooling): per-scene clips + timed captions (burned-in ASS and an SRT).

usage: python build_video.py <audio_dir> <ext> <out.mp4>
  audio_dir holds one clip per scene named <scene id>.<ext>, and optionally timing.json
  ({scene id: [[word, start, end], ...]}) for word-accurate caption timing.
Audio stays lossless (PCM) until one final AAC encode; loudness is normalised in two passes with
a single constant gain, so quiet word tails are never pumped up.
"""
import json
import os
import re
import subprocess
import sys

V = os.path.dirname(os.path.abspath(__file__))
AUDIO_DIR, EXT, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
LEAD = 0.25  # seconds of picture before speech starts in each scene
TAIL = 0.9  # seconds after speech ends
MAXC = 66  # max characters per caption chunk (one line at 46 px; widths checked in pixels)
VIDEO_CRF = '24'
AUDIO_BITRATE = '96k'


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace', **kw)


def duration(path):
    return float(run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', path]).stdout.strip())


def silences(path, noise='-38dB', d='0.16'):
    err = run(['ffmpeg', '-hide_banner', '-i', path, '-af', f'silencedetect=noise={noise}:d={d}', '-f', 'null', '-']).stderr
    starts = [float(x) for x in re.findall(r'silence_start: ([\d.]+)', err)]
    ends = [float(x) for x in re.findall(r'silence_end: ([\d.]+)', err)]
    return [((a + b) / 2) for a, b in zip(starts, ends)]


def clean(t):
    return t


SPOKEN = [('0.84', 'zero point eight four'), ('0.78', 'zero point seven eight'), ('1.07', 'one point oh seven'),
          ('45.6', 'forty five point six'), ('47.6', 'forty seven point six')]


def spoken(t):
    """Caption text as the narrator says it, so caption chunks and spoken words can be lined up."""
    for a, b in SPOKEN:
        t = t.replace(a, b)
    return t


def alnum(t):
    return re.sub(r'[^0-9a-z]', '', t.lower())


BREAK_BEFORE = {'and', 'or', 'with', 'for', 'where', 'that', 'to', 'in', 'using', 'but'}


def wrap(text):
    """Word-wrap text to MAXC, breaking before a joining word ("and", "where") when that leaves a
    reasonable line, so no line ends on "a" or splits "preventive maintenance". Returns (lines, rest)."""
    lines, line = [], []
    for w in text.split():
        if line and len(' '.join(line + [w])) > MAXC:
            cut = next((i for i in range(len(line) - 1, 0, -1)
                        if line[i].lower() in BREAK_BEFORE and len(' '.join(line[:i])) >= 25), None)
            if cut:
                lines.append(' '.join(line[:cut]))
                line = line[cut:] + [w]
            else:
                lines.append(' '.join(line))
                line = [w]
        else:
            line.append(w)
    return lines, ' '.join(line)


def chunks(text):
    """Caption chunks of at most MAXC characters: whole sentences when they fit, otherwise clauses
    (split at ", " and ": ", never inside "58,000") packed greedily, otherwise word-wrapped."""
    out = []
    for sent in re.split(r'(?<=[.!?])\s+', clean(text).strip()):
        if len(sent) <= MAXC:
            out.append(sent)
            continue
        cur = ''
        for part in re.split(r'(?<=[,:])\s+', sent):
            if cur.endswith(':') and len(cur) >= 30:  # a long lead-in before a colon gets its own line
                out.append(cur)
                cur = ''
            joined = (cur + ' ' + part).strip()
            if len(joined) <= MAXC:
                cur = joined
            elif len(part) <= MAXC:
                out.append(cur)
                cur = part
            else:
                lines, cur = wrap(joined)
                out.extend(lines)
        if cur:
            out.append(cur)
    # join short neighbouring sentences ("Scan it. Report it.") when they still fit one line
    merged = []
    for c in out:
        if merged and len(merged[-1]) + len(c) + 1 <= MAXC and (len(c) < 22 or len(merged[-1]) < 22):
            merged[-1] += ' ' + c
        else:
            merged.append(c)
    return merged


def word_bounds(parts, words):
    """Switch captions in the gap between the last word of one chunk and the first word of the next.
    Returns None when the caption text and the spoken words do not line up."""
    cum, c = [], 0
    for w in words:
        c += len(alnum(w[0]))
        cum.append(c)
    need = [len(alnum(spoken(p))) for p in parts]
    if not words or abs(sum(need) - c) > 2:
        return None
    bounds, acc = [], 0
    for k in range(len(parts) - 1):
        acc += need[k]
        j = min(next(i for i, v in enumerate(cum) if v >= acc), len(words) - 2)
        bounds.append((words[j][2] + words[j + 1][1]) / 2)
    return bounds


def ts_srt(t):
    ms = int(round(max(0, t) * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f'{h:02d}:{m:02d}:{s:02d},{ms:03d}'


def ts_ass(t):
    cs = int(round(max(0, t) * 100))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f'{h}:{m:02d}:{s:02d}.{cs:02d}'


timing_path = os.path.join(AUDIO_DIR, 'timing.json')
TIMING = json.load(open(timing_path, encoding='utf-8')) if os.path.exists(timing_path) else {}

scenes = json.load(open(os.path.join(V, 'scenes.json'), encoding='utf-8'))
os.makedirs(os.path.join(V, 'seg'), exist_ok=True)
t0, cues, listing = 0.0, [], []
for s in scenes:
    clip = os.path.join(AUDIO_DIR, f"{s['id']}.{EXT}")
    a = duration(clip)
    D = round(LEAD + a + TAIL, 3)
    frame = os.path.join(V, 'frames', s['id'] + '.png')
    seg = os.path.join(V, 'seg', s['id'] + '.mkv')
    r = run(['ffmpeg', '-v', 'error', '-y', '-loop', '1', '-framerate', '30', '-i', frame, '-i', clip, '-filter_complex',
             f"[0:v]format=yuv420p,fade=t=in:st=0:d=0.25,fade=t=out:st={D - 0.25:.3f}:d=0.25[v];"
             f"[1:a]aresample=48000:resampler=soxr,adelay={int(LEAD * 1000)}:all=1,apad,atrim=0:{D},"
             f"aformat=channel_layouts=mono[a]",
             '-map', '[v]', '-map', '[a]', '-t', str(D), '-c:v', 'libx264', '-preset', 'medium', '-crf', '18', '-tune', 'stillimage',
             '-r', '30', '-c:a', 'pcm_s16le', '-ar', '48000', '-ac', '1', seg])
    if r.returncode:
        sys.exit(f"segment failed {s['id']}: {r.stderr}")
    listing.append(f"file '{seg.replace(os.sep, '/')}'")

    parts = chunks(s['say'])
    bounds = word_bounds(parts, TIMING.get(s['id'], []))
    if bounds is None:
        if TIMING:
            print(f"  note: {s['id']} captions fell back to pause detection")
        # Split by characters, snapping sentence/comma ends to real pauses in the clip.
        total = sum(len(p) for p in parts)
        pauses = silences(clip)
        bounds, acc = [], 0
        for p in parts[:-1]:
            acc += len(p)
            est = a * acc / total
            if p[-1:] in '.,:;?!' and pauses:
                near = min(pauses, key=lambda x: abs(x - est))
                if abs(near - est) < 0.9:
                    est = near
            bounds.append(est)
    start = t0 + LEAD
    for k, p in enumerate(parts):
        end = t0 + LEAD + (a if k == len(parts) - 1 else bounds[k])
        cues.append((start, end, p))
        start = end
    t0 += D

open(os.path.join(V, 'list.txt'), 'w', encoding='utf-8').write('\n'.join(listing) + '\n')

with open(os.path.join(V, 'captions.srt'), 'w', encoding='utf-8') as f:
    for i, (a, b, txt) in enumerate(cues, 1):
        f.write(f'{i}\n{ts_srt(a)} --> {ts_srt(b - 0.02)}\n{txt}\n\n')

ass = ['[Script Info]', 'ScriptType: v4.00+', 'PlayResX: 1920', 'PlayResY: 1080', 'WrapStyle: 0', 'ScaledBorderAndShadow: yes', '',
       '[V4+ Styles]',
       'Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, '
       'ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding',
       'Style: Cap,Segoe UI Semibold,46,&H00FFFFFF,&H00FFFFFF,&HB0101614,&HB0101614,0,0,0,0,100,100,0,0,3,12,0,2,180,180,40,1',
       '', '[Events]', 'Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text']
for a, b, txt in cues:
    ass.append(f'Dialogue: 0,{ts_ass(a)},{ts_ass(b - 0.02)},Cap,,0,0,0,,{txt}')
open(os.path.join(V, 'captions.ass'), 'w', encoding='utf-8').write('\n'.join(ass) + '\n')

r = run(['ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', os.path.join(V, 'list.txt'), '-c', 'copy',
         os.path.join(V, 'concat.mkv')])
if r.returncode:
    sys.exit('concat failed: ' + r.stderr)

# Loudness: measure, then one constant gain to TARGET_LUFS with a look-ahead peak limiter catching the
# few loud syllables. No gain riding (loudnorm's dynamic mode would lift word tails between phrases).
TARGET_LUFS = -17.0


def loudness(path):
    err = run(['ffmpeg', '-hide_banner', '-i', path, '-vn', '-af', 'ebur128=peak=true', '-f', 'null', '-']).stderr
    summary = err[err.rindex('Summary:'):]
    return float(re.search(r'I:\s+(-?[\d.]+) LUFS', summary).group(1)), float(re.search(r'Peak:\s+(-?[\d.]+) dBFS', summary).group(1))


in_i, in_tp = loudness(os.path.join(V, 'concat.mkv'))
gain = TARGET_LUFS - in_i + 0.3  # +0.3 dB covers the loudness the limiter shaves off
ln = f'volume={gain:.2f}dB,alimiter=limit={10 ** (-1.5 / 20):.4f}:attack=5:release=80:level=disabled'

# Burn captions (run inside V so the filter paths have no drive-letter colons) and encode the audio once.
SUBS_FILTER = 'subtitles=captions.ass:fontsdir=fonts' if os.path.isdir(os.path.join(V, 'fonts')) else 'subtitles=captions.ass'
r = run(['ffmpeg', '-hide_banner', '-y', '-i', 'concat.mkv', '-vf', SUBS_FILTER,
         '-c:v', 'libx264', '-preset', 'slow', '-crf', VIDEO_CRF, '-tune', 'stillimage', '-r', '30', '-pix_fmt', 'yuv420p',
         '-af', ln + ',aresample=48000:resampler=soxr', '-c:a', 'aac', '-b:a', AUDIO_BITRATE, '-ac', '1',
         '-movflags', '+faststart', OUT], cwd=V)
if r.returncode:
    sys.exit('burn failed: ' + r.stderr[-2000:])
out_i, out_tp = loudness(os.path.join(V, OUT))
print(f'loudness in {in_i} LUFS (peak {in_tp}) -> gain {gain:+.2f} dB -> out {out_i} LUFS, true peak {out_tp} dBTP')
print(f'video {OUT}: {t0:.2f}s, {len(cues)} captions')
