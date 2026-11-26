# External materials carried over from the archived build

These files came from the `ccri` harness that was archived on 25 Nov 2026 and removed on 26 Nov 2026.
They are kept here because nothing else replaces them. They are **not** the analysis of this project and
they are **not** findings.

## `questions.csv` — the CivicActions question set

188 rows: 60 base questions in three wordings (`orig`, `para1`, `para2`) plus 8 control items.
Columns: `base_id, variant, type, question, gold_answer, gold_source, is_control`.

- Corpus: CivicActions Guidebook, commit `b4f02535699245144704584e427086b3524f1c29`, licence CC BY 4.0.
- Composition: 15 factual, 15 procedural, 15 multi-hop, 15 unanswerable.
- Every gold answer was checked against its source file at that commit. Eight rows were corrected
  during that check (Q007, Q015, Q016, Q017, Q039, Q041, Q042, Q060); one question was replaced because
  its subject was present in the corpus after all.
- Two questions (Q058 pension match, Q059 AI policy) mention a topic the corpus raises but never
  answers. They are the sharpest test of a justified refusal and should be kept.

## `pilot-20261125-232317-b7fc/` — the only real-model run that exists

A technical pilot, not an experiment: 3 base questions, 9 prompts, 27 answers, 54 API calls
(27 generation + 27 judging), 58,785 tokens, 41 seconds, `deepseek-flash` with thinking disabled,
`tfidf` retrieval.

Files: `calls.jsonl` (one line per API call with the model returned, token counts and timestamp),
`judge.jsonl` (four scores per answer), `runs.jsonl` (the three runs per wording), `consistency.csv`,
`manifest.json` (configuration as actually used, not as configured).

What it proves: the pipeline runs end to end against the live API and the cost is small. What it does
not prove: anything about CCRI. With three answerable questions there is no variance to model, no
unanswerable case, and no human rating.

## `docs/review/` — documents from the same build

- `RUBRIC.md` — the 1/0 acceptability rubric with its four decision rules. The instrument the raters use.
- `ANNOTATION.md` — the annotation procedure: blindness, adjudication, kappa, the author-as-rater rule.
- `DISSERTATION_REVIEW.md` — the review of the thesis draft against the UCAM handbook. Its item A7
  (ethics clearance) is the gate described in the clearance form.

## Why this folder exists

Because a single project is easier to defend than four. If a chapter cites the question set or the
pilot, the file is here, next to the code that produced it, and the provenance is written down.
