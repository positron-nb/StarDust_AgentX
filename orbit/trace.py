"""Word-by-word trace of ORBIT in the terminal.

    python -m orbit.trace "black running shoes no wait white size 9 under 2000 please"
    python -m orbit.trace --id dev-0040          # a dev request by id
"""
from __future__ import annotations

import argparse
import sys

from .config import OrbitConfig
from .evaluation.harness import load_requests, official
from .pipeline import OrbitAgent


def trace(text: str, config: OrbitConfig | None = None, out=sys.stdout) -> OrbitAgent:
    ev = official()
    tools = ev.Tools()
    agent = OrbitAgent(tools, config=config or OrbitConfig.from_env(), keep_trace=True)
    agent.start("trace")
    w = out.write
    w(f"backend: {type(agent.backend).__name__}   commit threshold: {agent.cfg.commit_threshold}\n\n")
    seen_events = 0
    for word in text.split():
        o = agent.observe(word)
        st = agent.trace[-1]
        f = {k: v for k, v in st.state.reported_filters().items() if v is not None}
        w(f"[{st.word_index + 1:2}] {word:14} intent={f}\n")
        for e in st.ledger:
            if e.kind != "new":
                w(f"      ledger: {e.kind} {e.slot} {e.old!r} -> {e.new!r}{'  (invalidates)' if e.invalidates else ''}\n")
        for e in agent.orch.events[seen_events:]:
            w(f"      SEARCH #{agent.orch.searches} ({e.reason}) {e.backend} q={e.query!r} filters={e.filters} "
              f"-> {e.n_results} {'complete' if e.complete else 'truncated'}{' cache' if e.cache_hit else ''}\n")
        seen_events = len(agent.orch.events)
        n = "-" if st.candidates is None else len(st.candidates)
        d = st.decision
        if "commit" in o:
            verdict, why = f"COMMIT {o['commit']}", ""
        elif agent.committed is not None:
            verdict, why = "(already committed)", ""
        else:
            verdict, why = "wait", ("; ".join(d.reasons))[:110]
        w(f"      candidates={n}  pattern={d.bucket} p={d.probability:.3f} lb={d.lower_bound:.3f} -> {verdict} {why}\n")
    final = agent.finish()
    r = agent.report
    w(f"\nFINAL {final}  ({r.note})\n")
    for k, c in r.checks.items():
        w(f"   {'ok ' if c['ok'] else 'BAD'} {k}: want {c['want']}, product {c['got']}\n")
    w(f"searches: {agent.orch.searches}   commit at word: "
      f"{agent.commit_word + 1 if agent.commit_word is not None else '-'} of {len(agent.words)}\n")
    return agent


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("text", nargs="?")
    ap.add_argument("--id")
    a = ap.parse_args(argv)
    if a.id:
        req = next(r for r in load_requests() if r["id"] == a.id)
        trace(req["text"])
        print(f"gold target: {req['target']}  earliest: {req.get('earliest')}  tags: {req.get('tags')}")
    else:
        trace(a.text or "black Pacevo running shoes size nine under four thousand please")


if __name__ == "__main__":
    main()
