# 3-minute demo video

**File:** `video/ORBIT_demo_StarDust.mp4` (1920×1080, 30 fps, H.264 + AAC, 177.2 s, burned-in captions).

The video is built from the project itself:

- **Dashboard scenes** are screenshots of the real demo page (`demo/static/index.html`). The agent is run on the scene's request up to the shown word, so every panel is the agent's actual state.
- **Cards** read their numbers from `reports/results.json`, `reports/calibration_cv.json`, `reports/ablation_results.json` and `video/voice_timeline.json`.
- **Narration** is Kokoro-82M (voice `af_heart`), run offline. The shopper's spoken request uses a Windows system voice; that recording is transcribed by `demo/voice_demo.py`, and its real timeline is shown.

## Rebuild

```bash
python video/make_shots.py                                  # dashboard screenshots (headless Edge/Chrome)
HF_HUB_OFFLINE=1 <kokoro-env>/python video/tts_kokoro.py   # narration clips + word timings
python demo/voice_demo.py video/audio/11_shopper.wav --json video/voice_timeline.json
python video/build_frames.py                                # 1920x1080 frames
cd video && python build_video.py audio wav ORBIT_demo_StarDust.mp4
```

## Scenes

| time | picture | narration |
|---|---|---|
| 0:00.0–0:09.9 | Title card | ORBIT Commerce, by team StarDust. A shopping agent that finds the right product before the shopper finishes speaking, and never commits to the wrong one. |
| 0:09.9–0:28.8 | Problem card: 21 wrong commits for the naive gate; scoring asymmetry | Guessing early is easy. Knowing when a guess is safe is hard. On the dev set, an agent that commits as soon as one product fits makes 21 wrong commits, because shoppers correct themselves after the product already looks certain. And a wrong commit costs more than a correct answer earns. |
| 0:28.8–0:48.1 | Pipeline card | ORBIT reads each word into a correction aware intent. One early search fetches every product that could still match, and later words narrow that pool locally. A calibrated commit gate decides when the shopper has stopped changing their mind, and the full request is checked again before the answer is final. |
| 0:48.1–0:58.4 | Live dashboard, real agent state: plain request | This is the live dashboard. Black, Pacevo, running shoes. Now one search, counted by the official tools, fetches the complete pool of four products. |
| 0:58.4–1:10.0 | Live dashboard, real agent state: One candidate left, but the gate waits | Size nine leaves one candidate, with no new search. The gate still waits. On our dev data, a product that has only just become unique was wrong about one time in ten. |
| 1:10.0–1:21.9 | Live dashboard, real agent state: Commit, then final verification | At the word for, the shopper is wrapping up. That pattern was right 51 times out of 51, so ORBIT commits two words early, and the final check passes on every constraint. |
| 1:21.9–1:33.1 | Live dashboard, real agent state: Mid-request correction | Now a correction. Black Urbanyx hoodie, size M. No wait, grey. The ledger records black to grey, the black pool is stale, so it is dropped and a second search runs. |
| 1:33.1–1:42.9 | Live dashboard, real agent state: Commit after the correction | The budget makes the product unique. The shopper has already corrected themselves, so ORBIT commits three words early, and the grey hoodie is verified. |
| 1:42.9–1:56.9 | Live dashboard, real agent state: Unique, but the request may not be over | Here the product is already unique at size XL, yet the gate waits. Then the shopper says: sorry, I meant M size. Committing at XL would have been wrong, the mistake the naive agent made 21 times. |
| 1:56.9–2:05.3 | Live dashboard, real agent state: Hindi-English request | Hindi English requests work too. Gulabi means pink, and the budget phrase means up to three thousand five hundred rupees. |
| 2:05.3–2:13.5 | Voice demo: the shopper's recorded request plays | Hi, I want black Pacevo running shoes, size nine, under four thousand, for my brother please. |
| 2:13.5–2:24.9 | Voice demo: timed words and the commit moment | That was speech. Offline speech to text gives every word with its time, and ORBIT committed the right product 0.78 seconds before the shopper stopped speaking. |
| 2:24.9–2:47.2 | Results card: official evaluator, CV, unseen-wording holdout, ablation | On the official evaluator, ORBIT scores 45.6 against the baseline's 20, with 100 percent accuracy, zero wrong commits, and 1.07 searches per request. Cross validation gives the same score, and on 300 requests with unseen wording it scores 47.6, again with zero wrong commits. |
| 2:47.2–2:57.2 | Closing card | No paid API, no GPU, and a fraction of a millisecond per word. ORBIT predicts early, searches once, and commits only when it is safe. |
