# Deploying and monitoring the index

Two stages turn the experimental pipeline into an instrument that can be served.
Both are implemented in `src/ccri/serving.py`, `src/ccri/conformal.py` and
`src/ccri/drift.py`, and exposed through the CLI.

## The distinction that matters

Human ratings fit and validate the index. They do **not** compute it.

After `freeze`, the instrument is a JSON file: a feature list, a scaler, a
coefficient vector and one conformal threshold. Scoring an answer reads that
file and needs no rater, no network and no model download.

## Modes

| Mode | Features | Needs a batch? | Use |
|---|---|---|---|
| `quality` | 4 | no — one answer is enough | per-request gating |
| `full` | 9 | yes — the nine generations per question | batch evaluation, release gates |

The held-out difference between the modes is the **price of consistency**: what
you lose when you cannot afford to ask the same question nine ways. It is
measured by `freeze`, not assumed.

## Freeze

```bash
python ccri-lab/scripts/run.py freeze \
    --run data/outputs/my-run \
    --mode quality \
    --alpha 0.10 \
    --output models/ccri-quality.json
```

The command prints the fingerprint, the conformal threshold and the held-out
report. Calibration uses out-of-fold predictions over development **questions**,
so the guarantee is not inflated by paraphrases of one question appearing on
both sides. The held-out partition is never touched.

## Score

```bash
python scripts/run.py score \
    --run data/outputs/my-run \
    --artifact models/ccri-quality.json \
    --output data/outputs/my-run/served.csv
```

Each row returns `p_accept`, a bootstrap interval, a decision and a conformal
set. A set holding both labels means *escalate*, not *reject*.

## Monitor

```bash
python scripts/run.py drift \
    --reference data/outputs/baseline-run \
    --current data/outputs/current-run \
    --artifact models/ccri-quality.json \
    --output data/outputs/drift.json
```

Population stability index and a two-sample Kolmogorov–Smirnov statistic are
computed on every feature and on the score distribution. Neither needs labels.
Verdict is `ok`, `watch` or `recalibrate`.

## The contract

**Invalidates the artifact:** a change to the judge model or prompt, a change to
the corpus, or a change to retrieval. Monitoring detects the third even when
nobody announces it.

**Keeps it honest:** a small audit sample re-estimates calibration between full
refits; the decision threshold is set from the cost of a missed failure rather
than fixed at 0.5; escalation rate is reported as an operating characteristic.

**Out of scope:** the index prioritises and gates. It does not authorise a
payment, an access grant or a regulatory notification on its own.
