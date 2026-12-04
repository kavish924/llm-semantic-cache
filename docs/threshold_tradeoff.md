# Choosing the similarity threshold

A cached answer is served when the cosine similarity between the new prompt's
embedding and a cached prompt's embedding is at least the threshold. That one
number trades two kinds of error against each other:

| Threshold | Hits | Risk |
|---|---|---|
| Lower (e.g. 0.80) | More paraphrases reuse an answer | **False hits**: a different question gets someone else's answer |
| Higher (e.g. 0.98) | Only near-identical wording hits | **False misses**: a genuine paraphrase pays for a new LLM call |

A false miss costs latency and money. A false hit returns a wrong answer, which is
usually worse, so when unsure, err high.

## What the proxy does today

The threshold depends on the prompt ([adaptive_threshold.py](../app/core/adaptive_threshold.py)):

| Prompt type | Detected by keywords like | Threshold | Cache lifetime ([ttl_classifier.py](../app/core/ttl_classifier.py)) |
|---|---|---|---|
| Creative | write, poem, story, essay | cache skipped (`bypass`) | not stored |
| Time-sensitive | today, latest, news, weather, price | 0.99 | 1 hour |
| Code | python, java, error, bug, algorithm | 0.90 | 6 hours |
| Everything else | — | `SIMILARITY_THRESHOLD` (0.85) | 24 hours |

Creative prompts skip the cache because a new poem is the point. Time-sensitive ones
need an almost exact match, because "today's news" asked tomorrow is a different
question even though the words are the same; the short lifetime covers that too.
Code questions are stricter than general ones because small wording changes
("in Python" vs "in Java") change the right answer.

The rules are keyword matches, so they misfire sometimes: "Who invented Python?" is
history but gets the code threshold.

## Measuring it on your own traffic

Every lookup is logged with its best similarity score. Two tools use that log:

**Near misses.** A lookup whose best score falls within `NEAR_MISS_MARGIN` (0.05)
below the threshold is logged with both prompts. Read them in Redis
(`LRANGE cache:near_misses 0 20`). If most pairs are the same question, the
threshold is too strict; if they are different questions, it is about right.

**Threshold replay.** `POST /api/cache/threshold-test` replays the logged scores
against candidate thresholds:

```json
{ "thresholds": [0.85, 0.88, 0.90, 0.93, 0.95], "min_hit_retention": 0.9 }
```

It returns the hit rate each threshold would have had, and recommends the strictest
threshold that still keeps 90% (`min_hit_retention`) of the hits the loosest one
gets. A looser threshold always has the highest hit rate, so hit rate alone can't
choose; the recommendation finds the point where loosening further buys few extra
hits for more risk.

The replay only knows scores, not whether a hit was correct. Before changing the
threshold, check a sample of hits near the new value by hand, or run the load test
(`load_test/run_load_test.py`): its `false_hits_on_unique_queries` count should
stay at 0.

## Caveats

- Scores depend on the embedding model. A threshold tuned for `gemini-embedding-001`
  does not carry over to another model; re-measure after switching.
- The replay mixes prompt types that used different thresholds, and ignores expiry
  and namespaces, so treat its numbers as a guide.
