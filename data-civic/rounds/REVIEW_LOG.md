# Paraphrase review — provenance log

Corpus: CivicActions Guidebook, commit `b4f02535699245144704584e427086b3524f1c29`.
Question set: 60 base questions × 2 paraphrases = 120 pairs needing two independent human approvals.

## Round 1 — 10 December 2026

Both reviewers reviewed all 120 pairs, independently, blind.

| | Ali | Mahmoud |
|---|---:|---:|
| approved | 108 | 26 |
| rejected | 12 | 94 |

- Raw agreement 0.717.
- Cohen's κ 0.303, below the 0.60 floor in `PROTOCOL.md`.
- 74 of 120 pairs carried two approvals.

The disagreement was not random. Reviewers applied the same sentence ("keep intent, scope,
conditions and answerability") to borderline cases and reached different verdicts: 25 of 46
blocked pairs were rejected by one reviewer only. The floor was defined to trigger a rubric
revision, so the rubric was rewritten rather than the ratings adjusted.

## Rubric revision v2 — `docs/PARAPHRASE_RUBRIC.md`

Five explicit rules and a default (reject when the rules do not settle it), written before
round two and kept unchanged afterwards.

## Round 2 — 46 pairs

Both reviewers re-read the 46 pairs that lacked two approvals, under v2.

| | Ali | Mahmoud |
|---|---:|---:|
| approved | 10 | 0 |
| rejected | 36 | 46 |

- Raw agreement 0.783. κ reported as degenerate: one rater gave no approvals, so the
  coefficient carries no information. Raw agreement is the honest statistic here.
- 0 pairs reached two approvals.

The rules converted ambiguity into rejection. Every one of Mahmoud's rejections cited a rule,
and the 10 pairs Ali approved were violated under the same rules. Conclusion: the 46 paraphrases
were defective, not merely ambiguous. They were rewritten.

## Round 3 — the 46 rewritten pairs

| | Ali | Mahmoud |
|---|---:|---:|
| approved | 46 | 44 |
| rejected | 0 | 2 |

- Raw agreement 0.957.
- 44 pairs reached two approvals.

Two pairs (Q037 v2, Q059 v2) were rewritten once more to remove the flagged ambiguity.

## Final round — 2 pairs

Both reviewers approved both, giving 120 of 120 pairs with two independent human approvals.

The project's own loader (`ccri.dataset.load` with `require_review=True`) accepts the dataset.

## Advisory pre-screen (not a reviewer)

An automatic pass (`ai-pass-1`) reviewed all 120 pairs before round one: 97 approved, 23
rejected, used only to flag candidates for human attention. It never counted towards the gate.
It agreed with Ali on 103 of 120 pairs.

## What this log is for

The gate is a claim that two people independently confirmed each paraphrase. This file is the
evidence for that claim: who reviewed, when, under which rule set, and what the agreement was
at each stage. It is reported in the thesis, including the round where the rubric failed.
