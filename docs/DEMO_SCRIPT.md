# Live demo runbook

```bash
python demo/server.py          # http://localhost:8765  (standard library only)
```

The page has three columns:

1. **Shopper types**, plus the **commit gate**: WAIT/COMMIT, the evidence pattern, the
   calibrated P(correct), the Wilson lower bound against the threshold, a sparkline of
   candidates per word, and the final verification.
2. **Predicted intent** (value, evidence text, confidence, explicit/inferred/corrected),
   **intent ledger**, and **what the shopper may say next**.
3. **Searches** (counted by the official `Tools`; reason, query, filters, completeness,
   latency) and **candidates** (real catalogue rows).

Controls: **Play** (auto, adjustable speed), **Next word** (one word at a time; best for
narrating), **Reset**, and example chips. You can also type any request.

## Suggested sequence (about 4 minutes; the jury can then type their own)

| # | chip | what to point at |
|---|---|---|
| 1 | Prompt example | at "black" nothing is searched; at "running shoes" one search fetches the complete pool of 4 black Pacevo running shoes; "size nine" and "under four thousand" filter it locally with no new search; the candidate count drops to one; at "for" (wrap-up evidence, pattern `closing_for`) PCAG commits P0063 at word 10 of 12, and verification passes |
| 2 | Correction + stale pool | the first search runs for *black* hoodies; "no wait, grey" shows `correction colour: black → grey`, the pool is invalidated and a second search runs; the commit comes after the correction (pattern `modification`) at word 15 of 18 |
| 3 | End correction (gate waits) | the product is unique at "medium" but the gate says WAIT (`fresh`, lower bound 0.857 < 0.92); "no, change that to large" arrives; the only commit is the corrected product; the naive gate made 21 wrong commits on dev in exactly this situation |
| 4 | Price correction | `max_price 2000 → 1500` is a correction but does **not** invalidate the pool (a lower budget only narrows it); two candidates become one; commit at "1500" |
| 5 | Negation | "but not Kudova" appears under *excluded*, not as a brand requirement; the only white size-9 running shoe left is committed |
| 6 | Late constraint | "also, in blue" closes the request; commit at "blue", 3 words early |
| 7 | Hindi-English | "gulabi" → pink, "saadhe teen hazaar tak" → max 3500 |
| 8 | Jury request | type anything; Next word, word by word |

## If something goes wrong

* Port busy: `python demo/server.py 8766`.
* No network: the demo runs fully offline on the official local search. The header says so.
* Terminal fallback: `python -m orbit.trace "your request"` prints the same decisions word by word.

## Voice demo (stretch goal)

```bash
python demo/voice_demo.py request.wav      # or --mic 6
```

It prints each recognised word with its timestamp, the moment ORBIT committed, and how many
seconds before the shopper stopped speaking that was.

