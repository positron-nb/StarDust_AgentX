# 3-minute demo video script

Recording setup: the screen shows the ORBIT dashboard (`python demo/server.py`), plus a
terminal for the benchmark. Narration is in quotes; [brackets] are on-screen actions. Use
**Next word** for the narrated parts so the words appear in sync with speech.

---

### 0:00–0:25 · The problem
[Title card: "Find the right product before the shopper finishes. Never the wrong one."]
"Shopping assistants wait until you finish, then search. A good salesperson is already walking
to the shelf halfway through 'black running shoes, size nine…', but doesn't hand you a box
until you've finished. Shoppers correct themselves: 'medium… no, change that to large.' An
assistant that commits too early shows the wrong product. The AgentX scorer charges a wrong
commit more than a correct answer earns."

### 0:25–0:55 · ORBIT
[Architecture strip from the architecture note]
"ORBIT, Online Retrieval with Belief-Informed Intent Tracking, does three things. It reads
the request word by word into a correction-aware intent. It runs one early search on Rezolve
Labs Semantic Product Search to fetch every product that could still match. And it commits
only when a calibrated gate says the shopper is done changing their mind. We call that gate
PCAG, the Prefix-Stable Candidate Agreement Gate."

### 0:55–1:40 · Progressive prediction and early retrieval
[Chip: Prompt example. Click Next word through to the end.]
- "black": "Colour black, explicit, confidence 1. No search yet; one word isn't worth a search."
- "Pacevo running shoes": "Category and brand. Now one search, counted by the official tools, returns the complete pool: four products."
- "size nine": "Size 9 filters the pool locally, with no new search. One candidate left. But the gate still says WAIT: the pattern is 'fresh', with a lower bound of 0.86 against a threshold of 0.92. On our dev data, a product that has only just become unique turns out wrong one time in ten."
- "under four thousand… for": "'for' is a wrap-up signal. Measured on dev: 51 out of 51 correct. COMMIT, two words before the end, and the final check passes on every constraint."

### 1:40–2:10 · Correction and late constraint
[Chip: Correction + stale pool. Next word.]
"Black Urbanyx hoodie, size M: first search. 'No wait, grey.' The ledger records a correction,
black to grey. The black pool is stale, so it's invalidated and a second search runs. Then the
budget makes the product unique, and because the shopper has already corrected themselves,
ORBIT commits."
[Chip: End correction (gate waits). Play quickly.]
"Here the product is unique at 'medium', and the gate waits. 'No, change that to large': this
is the case that made a naive agent commit wrongly 21 times on dev."

### 2:10–2:40 · Confidence-gated commitment and Rezolve
[Commit gate panel; then the header showing the backend; then the search events]
"Every confidence shown is a measured frequency with a Wilson lower bound, so rare patterns
can't sneak through. The threshold, 0.92, is the break-even point of the official score.
Search runs on Rezolve Semantic Product Search over a knowledge base holding the catalogue.
Its hasMore flag tells the gate when a candidate pool is complete, and every call is counted."
*(If live credentials are available at recording time, show the green 'Rezolve (live)' badge and a search event with backend `rezolve`. Otherwise say plainly: "In this recording search runs on the official local backend; the Rezolve client is wired and switches on with our key.")*

### 2:40–3:00 · Results and innovation
[Terminal: `python evaluate.py --agent ../orbit_agent.py` output; then the results table]
"On the official evaluator: score 45.6 against the baseline's 20, 100% accuracy, zero wrong
commits, 1.07 searches per request, a fraction of a millisecond per word. Cross-validated: the
same. On 300 unseen-wording requests: 47.6, zero wrong commits. ORBIT predicts early, searches
once, and commits only when it's safe."

---

**Do not claim** live Rezolve numbers unless `reports/rezolve_live_check.json` exists from a
real run. **Do not show** dev numbers as hidden-set numbers.
