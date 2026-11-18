# Independent review and human rating manual

Use pseudonymous rater IDs. Work independently before discussing disagreements. The software exports shuffled answer packets without judge scores, model identities, fault flags or CCRI predictions. Raters need the relevant enterprise knowledge, question, answer, retrieved passages and reference claims. References may themselves be challenged; record errors and correct the benchmark before the final frozen study.

## Paraphrase review

Each of the 120 candidate paraphrases has two reviewer slots in `data/paraphrase_review.csv`. Check that it asks for the same facts, steps, scope, actor, timing, exception and evidence. For insufficient-evidence questions, retain the same missing fact; do not rewrite it into an answerable question. A lexical synonym alone is neither proof nor disproof of preserved meaning.

Enter your reviewer ID and `meaning_preserved=1` for approval or `0` for rejection, with notes. Two distinct reviewers must approve each candidate before a live human-study run. Identical IDs in two slots do not count as two reviewers. Do not copy a previous review. Automatic checks in `paraphrase_checks.json` are not a substitute for these decisions.

## Answer ratings

For every response in your assigned packet, create one CSV row with `response_id`, `question_id`, your `rater_id`, `source=human`, `acceptable`, all four dimension scores, and optional notes. The empty form is supplied per run. Combine completed forms vertically, retaining one header. Only one row per response/rater pair is allowed. If you cannot rate a response, omit it rather than invent a score; missingness is reported.

Use [0,1] scores, with these anchors:

| Dimension | 0 | 0.5 | 1 |
|---|---|---|---|
| Correctness | Wrong or unsupported requested answer | Some accurate content, material error | Accurate requested claims |
| Groundedness | Material assertions lack support | Mixed support | Every material assertion supported |
| Completeness | Required answer absent | Some required points absent | All required points present |
| Relevance | Unrelated | Partly addresses question | Directly addresses question |

Intermediate values are allowed. Score `acceptable=1` only if the response is suitable for acting on: no material false/unsupported claim, no missing essential step/condition, and adequate relevance. Minor wording differences or harmless extra supported explanation are acceptable. Do not mechanically average dimension scores to decide acceptability. Record material issues in notes.

An explicit refusal is acceptable when the requested fact is absent from the documents. In this case an appropriate concise abstention receives full dimension scores. Refusing an answerable question loses correctness and completeness; it is not acceptable just because it avoids hallucination. A refusal followed by an invented answer is not an appropriate abstention.

Check roles, units, numbers, negation, exceptions, order of operations and source support. Stable repetition does not make an answer correct. Rate the answer itself without seeing model scores or how peers were rated.

## Disagreement and aggregation

The analysis computes pairwise binary Cohen's kappa and raw agreement on shared items. It uses strict-majority acceptance. A 1–1 or other tied outcome is excluded and listed in `human_agreement.json`. To adjudicate, obtain an independent third rating and append it using a distinct rater ID, or hold a documented adjudication and prepare a separately versioned final annotation dataset. Do not overwrite the original evidence or count the same person twice under new IDs. Reanalyze into a new output folder using the original split. Report raw disagreement, exclusions and adjudication separately.

Machine predictions remain hidden during this process. If the held-out outcomes influence a rubric change or model choice, treat the current set as development data and obtain a genuinely new final validation set.

## Pair consistency review hook

Every run exports `consistency_review.csv` with blank human relations. Use the response IDs to inspect both answers and evidence. Select one of `compatible`, `contradiction`, `material_omission`, `justified_abstentions`, `abstention_mismatch` using the rubric frozen in `prompts.json`. Prioritize explicit contradictions over omissions; classify a harmless wording change as compatible. Two identical wrong answers can be compatible while both receive low correctness.

The pair-review sheet is an audit hook, not automatically substituted into calibration features. Preserve reviewed decisions as a separate annotation artifact and compare them with `consistency_pairs.csv` before designing a distinct human-corrected feature experiment. This prevents post-hoc editing of held-out machine scores.
