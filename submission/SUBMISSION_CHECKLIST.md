# Round 1 checklist (problem statement as revised by the organisers)

The organisers removed the Rezolve Labs requirement; teams may use any model. Round 1 asks for
an abstract (max 500 words), a 3-minute demo video, and the code repository with outputs on
the public dev set, all in one Google Drive folder.

| item | status | evidence |
|---|---|---|
| Starter kit inspected, unchanged | ✅ | `starter_kit/` is byte-identical to the official download (re-checked after the revision) |
| Baseline reproduced | ✅ | `reports/official_baseline_dev_stdout.txt`: 20.0, accuracy 0.527 |
| Filter prediction with a confidence that decides commit or wait | ✅ | `orbit/intent/`, PCAG in `orbit/decision/commit_policy.py`, `orbit/models/pcag_calibration.json` |
| Early searches, checked against the full request | ✅ | first search on average 43% into the request; `orbit/decision/final_verifier.py` |
| Mid-request corrections and late constraints | ✅ | 55 correction and 50 late-constraint dev requests: 100% accuracy, 0 wrong commits |
| Stretch: Hindi-English code-mixed requests | ✅ | 25 code-mixed dev requests at 100%; `tests/test_multilingual.py` |
| Stretch: voice demo with speech-to-text | ✅ | `demo/voice_demo.py` (faster-whisper, offline); sample recordings in `demo/samples/` |
| Stretch: tunable limit on wasted searches | ✅ | `max_searches_per_request` (`ORBIT_MAX_SEARCHES_PER_REQUEST`), sweep in the ablation report |
| Official public benchmark executed | ✅ | `reports/official_evaluate_dev_stdout.txt`, `reports/dev_results.jsonl` |
| Automated tests pass | ✅ | 67/67 (`python -m unittest discover -s tests`) |
| Abstract ≤ 500 words | ✅ | `submission/ABSTRACT.md` |
| 1-page architecture note | ✅ | `submission/ARCHITECTURE_NOTE.md` |
| 3-minute demo video | ✅ | `video/ORBIT_demo_StarDust.mp4` (2:57); scene list in `submission/DEMO_VIDEO_SCRIPT.md` |
| Code repository | ✅ | private GitHub repo `positron-nb/StarDust_AgentX`; the same code as a zip in the Drive folder |
| Final presentation prepared | ✅ | `submission/FINAL_PRESENTATION.md` |

## Left for the team

1. The team leader, Abhishek Kumar Singh, pastes the Drive folder link into the Techfest
   "Submission Link" field before 30 November 2026, 11:59 PM IST.
2. The GitHub repository is private, so judges cannot open its link. The zip in the Drive folder
   is the code they can read.
