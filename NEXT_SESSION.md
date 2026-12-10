# Where the project stands — 10 December 2026, evening

Stop point before the second experimental condition.

## Done

- Corpus built from the pinned CivicActions commit: 39 documents, 60 questions, 120 paraphrases.
- Paraphrase gate closed: 120/120 pairs carry two independent human approvals, after three
  review rounds and a rubric revision. Evidence in `data-civic/rounds/REVIEW_LOG.md`.
- Full run complete: `data/outputs/full-civic-1` — 540 answers, 540 judge calls, 2160 pairs.
  Real DeepSeek calls, no bypass, `smoke_test: False`.
- Human answer ratings complete: 540 answers, both raters, consensus labels in
  `data-civic/labels-full-civic-1.csv`.
- Analysis complete: `data-civic/analysis/`.

## The result

Held-out (18 questions, 162 answers, 87% accepted):

| method | Brier | AUC |
|---|---:|---:|
| quality_only | 0.149 | 0.592 |
| consistency_only | 0.207 | 0.330 |
| calibrated_quality_only | 0.116 | 0.665 |
| ccri | 0.128 | 0.580 |

CCRI vs calibrated quality-only: +0.0116, interval [-0.004, +0.034], no detectable difference
and the point estimate runs against the hypothesis. Consistency alone ranks worse than chance.

Two decisions that must be reported, not buried:

1. Consensus rule: a rejection by either rater stands; the 34 ties were counted as rejections.
2. Paraphrase rubric v2 was written after round one, before round two (kappa 0.303 < 0.60 floor).

## Why the result is not yet a finding

One system, one corpus, one condition, and the system is right 87% of the time. A reader will
ask whether consistency fails to help because it is uninformative or because this system rarely
fails. One harder condition answers that question either way.

## Next step

1. Run a second configuration with a deliberately weaker retrieval, so the system actually fails:

```
export PYTHONPATH=src DEEPSEEK_API_KEY=<key>
python scripts/run.py collect --config config/deepseek.json \
  --output data/outputs/hard-civic-1 --concurrency 6 --retrieval-top-k 1
```

   Check `scripts/run.py collect --help` first: if `--retrieval-top-k` does not exist, add it to
   the config as `"retrieval": {"top_k": 1}` and re-check the config schema.

2. Rate a subset, not all 540: rebuild the page with `--share 0.5`, both raters.

3. Analyse the same way, then compare the two conditions.

## Loose ends

- `src/ccri/human.py` now treats a tie as a rejection (was: excluded). Revert if the write-up
  decides to adjudicate instead.
- `docs/CHAPTER_3_DISSERTATION.md` is 1412 words and still references the old run.
- Chapter 4 is unwritten. The analysis folder has every table and figure it needs.
- Branch `docs/chapter3-latest`, no push access at the moment.
