# Definition of done: status

| item | status | evidence |
|---|---|---|
| Official starter kit inspected | ✅ | `starter_kit/` (byte-identical to the official Drive zip `ps1-anticipatory-commerce-no-rezolve.zip`) |
| Baseline reproduced | ✅ | `reports/official_baseline_dev_stdout.txt`: 20.0, accuracy 0.527, as the README states |
| Evaluator interface preserved | ✅ | `orbit_agent.py` `Agent` class; evaluator and search untouched |
| Incremental intent prediction | ✅ | `orbit/intent/`; dev filter accuracy 1.00 on all five slots (in-sample) |
| Confidence-aware decisions | ✅ | PCAG (`orbit/decision/commit_policy.py`), calibration table + 5-fold CV |
| Early searches | ✅ | first search on average 43% into the request; 1.07 searches/request |
| Rezolve Labs capability genuinely integrated | ⚠️ code-complete, **not verified live** | `orbit/retrieval/rezolve_client.py`, `backends.py`, `scripts/`; needs team API key + `scripts/rezolve_live_check.py` |
| Corrections handled | ✅ | 55 dev correction requests: 100% accuracy, 0 wrong commits; `tests/test_corrections.py` |
| Late constraints handled | ✅ | 50 dev late-constraint requests: 100% accuracy, 0 wrong commits |
| Product constraints verified | ✅ | `orbit/decision/final_verifier.py`; per-slot checks in the demo |
| Search budget tunable | ✅ | `max_searches_per_request` (`ORBIT_MAX_SEARCHES_PER_REQUEST`), sweep in the ablation |
| Wrong-commit scenarios tested | ✅ | naive-gate ablation (21 wrong) vs PCAG (0); end-correction tests |
| Hindi-English stretch tests | ✅ | `tests/test_multilingual.py`; 25 code-mixed dev requests at 100% |
| Official public benchmark executed | ✅ | `reports/official_evaluate_dev_stdout.txt`, `reports/dev_results.jsonl` |
| Results compared honestly with baseline | ✅ | `reports/benchmark_report.md` (in-sample caveat, CV, first-run history) |
| Automated tests pass | ✅ | 68/68 (`python -m unittest discover -s tests`) |
| Demo application works | ✅ | `python demo/server.py`; checked in a browser |
| Architecture note | ✅ | `submission/ARCHITECTURE_NOTE.md` |
| Abstract ≤ 500 words | ✅ | `submission/ABSTRACT.md` (494 words including title) |
| 3-minute demo script | ✅ | `submission/DEMO_VIDEO_SCRIPT.md` (the video itself must be recorded by the team) |
| Repository ready | ✅ | README, requirements, `.env.example`, `.gitignore`; not yet pushed to a remote |
| Final presentation prepared | ✅ | `submission/FINAL_PRESENTATION.md` (outline, walkthrough, Q&A) |

## Left for the team

1. **Rezolve live verification.**
   - Redeem the coupon and put the key in `.env`.
   - Run `python scripts/rezolve_setup.py`, then `python scripts/rezolve_live_check.py`.
   - Add the numbers from `reports/rezolve_live_check.json` to the architecture note and the video.
   - If the authenticated API reference differs from the starter-kit README, adjust the
     `REZOLVE_*` variables, not the code.
2. **Record the 3-minute video** from `submission/DEMO_VIDEO_SCRIPT.md`.
3. **Push the repository** to GitHub and put the link, the abstract, the architecture note,
   `reports/dev_results.jsonl` and the video in one Google Drive folder, as the rules require.
   The team leader submits the folder link.
