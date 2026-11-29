# Research notes

Each entry gives the insight, what ORBIT adopts or deliberately does not, and how it bears on
the AgentX score. Summaries are paraphrased from the abstracts or READMEs (read on 23 Nov 2026).
Benchmark numbers quoted from other projects belong to *their* datasets and evaluation rules and
say nothing about AgentX.

## Papers named in the brief

### 1. ProductAgent: Benchmarking Conversational Product Search Agent with Asking Clarification Questions
Ye et al., EMNLP 2025 Industry Track, pp. 383–398 · https://aclanthology.org/2025.emnlp-industry.25/

* **Insight:** shopping as *demand clarification*. An LLM agent keeps structured dialogue memory,
  summarises candidate products into feature statistics, and retrieves over hybrid symbolic and
  dense indices in a closed loop. It is evaluated with an LLM user simulator (PROCLARE, 2,000
  sessions).
* **Adopted:**
  - structured memory (our slot schema and ledger);
  - "feature statistics over current candidates" (our hypothesis engine shows the distribution
    of unstated attributes over the candidates still possible);
  - a symbolic hard-filter path (exact catalogue filters) that makes candidate uniqueness checkable.
* **Not adopted:** asking questions. AgentX is one-directional streaming text, so the agent can
  only wait. There is also no LLM per turn: latency and the per-word budget make it unnecessary
  for this catalogue.
* **For AgentX:** symbolic filters make "unique candidate" a *verifiable* event, and that event
  is the only thing the commit gate acts on.

### 2. Early Classification of Time Series: A Survey and Benchmark
Renault et al., TMLR 2025 · https://mlanthology.org/tmlr/2025/renault2025tmlr-early/

* **Insight:** separate the *prediction* component from the *decision* (trigger) component, and
  evaluate earliness against misclassification cost. The paper benchmarks nine algorithms.
* **Adopted:** the central split of ORBIT.
  - Prediction: the parser, the pool, and the unique candidate.
  - Decision: PCAG.
  - Evaluation: earliness against cost, done with the official score (+0.6 × earliness, −1 per wrong commit).
* **Not adopted:** time-series classifiers. Our "series" is discrete and symbolic.
* **For AgentX:** the trigger is tuned against the real cost ratio. The break-even
  P(correct) ≈ 0.92 sets the threshold.

### 3. On Calibration of Modern Neural Networks
Guo et al., ICML 2017 · https://proceedings.mlr.press/v70/guo17a.html

* **Insight:** confidence scores are often miscalibrated. Simple post-hoc calibration
  (temperature scaling, a one-parameter Platt variant) works well. ECE is the standard metric.
* **Adopted:** post-hoc calibration on held-out data, and ECE / Brier for comparing methods.
  We implemented histogram binning, Platt (sigmoid) and Platt + isotonic.
  - Binned estimate: best held-out ECE (0.014).
  - Platt + isotonic: best Brier (0.044).
* **Not adopted:** temperature scaling itself. There are no logits to scale; our evidence is
  categorical.
* **For AgentX:** the reported `confidence` is a frequency measured on dev, not a made-up score.

### 4. SelectiveNet: A Deep Neural Network with an Integrated Reject Option
Geifman & El-Yaniv, ICML 2019 · https://proceedings.mlr.press/v97/geifman19a.html

* **Insight:** selective prediction trades coverage for risk. SelectiveNet learns the reject
  option jointly with the classifier.
* **Adopted:** the risk-coverage framing.
  - WAIT is the reject option. Coverage is the early-commit rate; risk is wrong commits per commit.
  - The decision uses a one-sided **Wilson lower bound**, a risk-control idea in the spirit of
    Geifman & El-Yaniv's earlier selective classification, so rare evidence patterns cannot pass.
  - The report includes a risk-coverage table from 5-fold CV.
* **Not adopted:** a jointly trained network. 300 requests are too few, and interpretability
  matters to the jury.
* **For AgentX:** in cross-validation, thresholds 0.90–0.93 give 75% coverage at 0 risk;
  0.85 gives 89% coverage at 6.4% risk (17 wrong commits).

### 5. Towards Scalability and Extensibility of Query Reformulation Modeling in E-commerce Search
Zhang et al., arXiv:2402.11202 (2024) · https://arxiv.org/abs/2402.11202

* **Insight:** map rare queries onto behaviour data of semantically similar common queries.
  The work is multilingual (Japanese, Hindi, English), uses Amazon online A/B tests, and reports
  small but real revenue lifts.
* **Adopted:** reformulate the shopper's partial words into a *canonical query* built from the
  understood slots, e.g. "grey Urbanyx hoodies". That query goes to search instead of the raw
  disfluent text, and code-mixed Hindi is normalised to catalogue vocabulary.
* **Not adopted:** learned reformulation from behaviour logs. We have no logs; synonyms and
  Hindi terms are curated in the lexicon instead.
* **For AgentX:** canonical queries make early searches stable across fillers ("um", "like") and
  across languages.

### 6. EComAgentBench: Benchmarking Shopping Agents on Long-Horizon Tasks with Distributed Hidden Intent
Du et al., arXiv:2606.17698 (EMNLP 2026 Industry Track per the page) · https://arxiv.org/abs/2606.17698

* **Insight:** shopper requirements are spread across sources, so agents must *verify candidates
  against every requirement* before committing. In the paper's evaluation of seven models, the
  strongest reaches 57.1%, and failures are traced to the source of the missed requirement.
* **Adopted:**
  - The final verifier re-checks every hard constraint of the full request, with per-slot pass/fail evidence.
  - The ledger keeps the *source* (evidence text and word index) of each requirement.
* **For AgentX:** verification is why accuracy does not depend on the early commit. A stale
  commit is never returned.

## Further 2026 work found during research

### 7. When Does Streaming Tool Use Help? Characterizing Tool-Intent Stabilization in Streaming RAG
Galbraith, arXiv:2606.20113 (Jun 2026) · https://arxiv.org/abs/2606.20113

* **Insight:**
  - It defines the word at which a speculative retrieval query *stabilises* on the answer.
  - It bounds the latency that can be hidden, from tool latency and input cadence.
  - On CRAG, about 74% of queries are "streamable".
* **Relation:** this is our "search early, refine locally" premise. A search issued at the
  first informative prefix is hidden behind the rest of the typing. On dev the first
  search fires on average 43% of the way through the request, which is the AgentX analogue.

### 8. EarlyCommit: Calibrated Word-by-Word Commitment for Robots Acting Before You Finish Speaking
Khan, arXiv:2610.20531 (Oct 2026) · https://arxiv.org/abs/2610.20531

* **Insight:** after each word, a fine-tuned encoder scores scene objects. The robot acts when the
  calibrated probability of the best object reaches τ; otherwise it waits. At τ = 0.9 it is right
  in at least 92% of its commits.
* **Relation:** this is the closest published idea to PCAG, and we cite it as such. Differences:
  - PCAG calibrates *evidence patterns about whether the requirements are final*, not object scores.
  - Retrieval guarantees candidate uniqueness, so the probability only has to cover "will the
    shopper change something?"
  - It uses a Wilson lower bound rather than a point estimate.
  - It needs no GPU or training data beyond dev.

### 9. Preference Is Not Permission: Personalizing the Auto-Purchase Line in Agentic Commerce
Shimizu et al., arXiv:2610.29216 (Oct 2026) · https://arxiv.org/abs/2610.29216

* **Insight:** models over-commit to purchases even when their own evidence says the warrant is
  missing. Commit boundaries are personal and only partly predictable.
* **Relation:** this supports our hard rule that the gate cannot commit while any evidence is
  unresolved, whatever the probability says. It also motivates exposing the threshold as a
  per-deployment setting.

## Methods we used that come from elsewhere

* **Histogram binning:** Zadrozny & Elkan, "Obtaining calibrated probability estimates from
  decision trees and naive Bayesian classifiers", ICML 2001.
* **Platt scaling:** Platt, "Probabilistic outputs for support vector machines", 1999.
* **Isotonic regression (PAV):** Zadrozny & Elkan, KDD 2002.
* **Wilson score interval:** Wilson, JASA 1927.
* **Reciprocal Rank Fusion:** Cormack, Clarke & Büttcher, SIGIR 2009.
* **ml_edm toolkit** (early decision making): github.com/ML-EDM/ml_edm, arXiv:2408.12925.
  Referenced, not used.

## Repositories studied

| repo | what it is | adopted | not adopted |
|---|---|---|---|
| [ML-EDM/ML-EDM](https://github.com/ML-EDM/ML-EDM) | companion page for "Machine Learning based Early Decision Making": ten open challenges (non-myopia, revocable decisions, …) with links; no code or experiments | the *revocable decision* framing: AgentX allows re-commits but charges each wrong one, so we treat commits as irrevocable | the ml_edm library (time-series specific) |
| [facebookresearch/faiss](https://github.com/facebookresearch/faiss) | dense vector similarity search | – | at about 1,000 products an in-memory candidate pool from the official search is enough; an ANN index would add complexity with no measured benefit |
| [qdrant/qdrant](https://github.com/qdrant/qdrant) | vector database with payload filtering | the idea of filtered search (hard filters + ranking in one call), which the official search's `filters` + `query` already give | running our own vector DB |
| [TikTokTechJam/ShoppingCopilot](https://github.com/TikTokTechJam/ShoppingCopilot) | multi-turn shopping agent: self-hosted LLM annotation, BM25 + embeddings, RRF + MMR; reports Hit@10 0.915 on its own evaluator | RRF to fuse retrieval sources; preference overrides across turns (our ledger) | a 27B model and about 4 s per turn: far outside a per-word budget |
| [TechJam2026/techjam-conversational-search](https://github.com/TechJam2026/techjam-conversational-search) | competition kit: 50k-product catalogue, ≤10 turns, score = 0.5 Hit@10 + 0.3 MRR + 0.2 efficiency | a reminder to read the evaluator first and optimise its formula, not a proxy | its metrics (ranking, not commitment) do not apply to AgentX |
| [vanesssalai/bbq_sauce_techjam](https://github.com/vanesssalai/bbq_sauce_techjam) | laptop-only agent: rule-based NLU (no LLM), BM25 + optional dense channel, RRF, cross-encoder rerank | the "rule-based NLU + hybrid retrieval, no hosted LLM" philosophy | a cross-encoder rerank: with hard filters the AgentX pool is usually unique, so there is nothing to rerank |

An earlier version of ORBIT included a Rezolve Labs search client, written when the problem
statement required a Rezolve capability. For it, other AgentX teams' public repositories were
consulted only for the shape of the Rezolve HTTP API. The organisers have since dropped the
Rezolve requirement, and that client has been removed. No code or design from those
repositories is in ORBIT.

## Speech-to-text for the voice demo

* **faster-whisper** (SYSTRAN; a CTranslate2 reimplementation of OpenAI's Whisper) runs the
  Whisper "base" model on CPU with word timestamps. We use it only in `demo/voice_demo.py`; the
  agent and the benchmark do not depend on it.

