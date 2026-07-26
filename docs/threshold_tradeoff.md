# The Similarity Threshold Tradeoff

This is the core talking point of the project: **there is no single "correct"
similarity threshold** — it's a tunable dial between hit rate and answer
accuracy, and the right value depends on the task.

## The tradeoff

- **Lower threshold (e.g. 0.90)** → more cache hits, but some hits will be
  "close enough" matches that return a slightly wrong or off-target answer.
- **Higher threshold (e.g. 0.98)** → hit rate drops, but nearly every hit
  returned is correct, because only near-identical prompts match.

## Why it isn't one-size-fits-all

Different task types have very different tolerance for approximate matches:

| Task type | Answer space | Recommended threshold |
|---|---|---|
| Classification (sentiment, yes/no, category) | Constrained — small set of valid answers | ~0.90 |
| Factual Q&A | Fairly constrained | ~0.95 (default) |
| Creative generation (poems, brainstorms, stories) | Effectively unbounded | ~0.98, or skip caching |

A classification task can tolerate a looser match because even a "wrong"
near-neighbor is likely to land on the same category. A creative-writing
prompt has no such safety net — two "similar" prompts can reasonably deserve
completely different, equally valid answers, so a loose match there just
means serving the wrong content.

## How this project handles it

1. **`app/core/adaptive_threshold.py`** classifies each prompt by task type
   using lightweight keyword heuristics and picks an appropriate threshold
   automatically.
2. **`/api/cache/threshold-test`** replays real logged traffic (see
   `app/core/query_log.py`) against a list of candidate thresholds and
   reports the hit rate you'd have gotten at each — no need to re-run
   traffic to explore the tradeoff curve.
3. **`/api/cache/near-misses`** surfaces queries that fell just below the
   threshold, so you can eyeball whether they *should* have hit, and spot
   patterns (like filler phrasing) worth normalizing before embedding.
4. **`adaptive_threshold.learn_from_feedback()`** lets a human or eval
   pipeline mark a hit as correct/incorrect, nudging that namespace's
   threshold up or down over time — a lightweight online-learning loop.

## What this project doesn't automatically know

Hit rate at a given threshold is measured directly from logged similarity
scores — that part is fully data-backed. Whether a given hit was actually
the *correct* answer is not something similarity score alone can tell you;
that requires either human review or an eval model comparing the cached
answer against what a fresh inference would have produced. The near-miss
log and the feedback-learning hook are the two places this project leaves
room to plug that in.
