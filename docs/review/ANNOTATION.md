# Rating session — how to run it

## Before anyone rates

- Ethics clearance and consent come first. No sheet is opened before that.
- Raters see answer text and evidence only. `human_sheet.csv` contains no judge scores, no
  consistency numbers and no system identifiers — keep it that way. Do not send `judge.jsonl`.
- Two raters, independently. They do not discuss items while rating.

## Filling the sheet

Columns: `answer_id, question, reference, answer, evidence, rater1, rater2, final`.

- Each rater fills **only their own column** with `1` or `0` (see `RUBRIC.md`).
- `final` is filled **after** both columns are complete, for disagreements only, by the adjudicator
  (a third read, or a discussion with the researcher present). Never overwrite `rater1`/`rater2`.
- Save as `results/human_sheet_filled.csv`.

## Then

```bash
python -m ccri human-agree
```

It prints raw agreement and Cohen's kappa, writes `results/labels.csv`, and reports how many
disagreements are still unresolved. Unresolved rows are dropped from the labels — the count is
printed so the sample never shrinks silently.

## What to report in the thesis

- number of answers rated, per rater and after adjudication;
- raw agreement and kappa, with the interpretation you are prepared to defend;
- how many disagreements were adjudicated and how;
- the fact that raters were blind to the automatic scores.
