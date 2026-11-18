# Executed validation

The project was executed on Windows using an isolated CPython **3.12.10** runtime and the versions in `requirements.txt`. The original machine had only the Windows Python application alias; a real runtime and dependencies were downloaded into this chat's `work/` directory. They are environment setup, not part of the portable code archive.

## Checks completed

- **17 unittest cases passed**, including an end-to-end 12-question experiment and deterministic replication.
- Full demonstration completed with **30 documents, 60 base questions, 180 query forms, 540 responses, 2,160 unordered consistency pairs and 1,620 explicitly simulated annotations**.
- Split contained **42 development / 18 held-out questions**, with **378 / 162 response rows** respectively. No question ID crossed partitions.
- All four baselines used the same held-out rows. Brier/ECE, ROC/AP, calibration bins, question/category summaries, paired bootstrap intervals, CSV/Excel and figures were produced.
- Exported logistic model JSON reproduced both models' held-out probabilities with maximum absolute error **0.0** in the executed round-trip check.
- Ollama `/api/chat`, JSON scoring, `/api/embed` and model-inventory parsing passed against an in-process local HTTP stub. **Actual Ollama inference was not executed**: model weights and an Ollama service were not provisioned here.
- Compiling all Python source files succeeded; `pip check` reported no broken requirements.
- The calibration figure was opened and visually checked. Figure titles identify simulated ratings.

Behavioral tests check stable wrong answers, negation and numeric/unit contradictions, omissions, justified versus unjustified refusals, cosine versus semantic agreement, invalid judge outputs, group splitting, chunk parameter validation, duplicate/mismatched human annotations, rating ties, endpoint binning, paired cluster bootstrap, deterministic generation and immutable-feature checks.

## Example interpretation

The supplied full demo's Brier scores are approximately 0.07687 (raw quality), 0.07388 (raw consistency), 0.00795 (calibrated quality) and 0.00691 (CCRI). These are **synthetic demonstration values** driven by canonical mock scores and simulated raters. The paired CCRI-minus-calibrated-quality Brier interval crosses zero (approximately −0.00272 to +0.00038). It does not establish incremental superiority even within this demonstration. No empirical human-validation claim should be made from these outputs.

## Re-run immediately in this existing workspace

The isolated runtime remains available locally. From PowerShell:

```powershell
Set-Location 'C:\Users\ahmed\Documents\Codex\2026-11-02\sf\outputs\ccri'
& 'C:\Users\ahmed\Documents\Codex\2026-11-02\sf\work\python\python.exe' scripts/run.py demo --config config/demo.json --output data/outputs/my-new-run
& 'C:\Users\ahmed\Documents\Codex\2026-11-02\sf\work\python\python.exe' -m unittest discover -s tests -v
```

For another machine or a separately extracted archive, follow the standard Python/virtual-environment setup in `README.md`. Choose a new output name each time. Package installation needs internet; the installed mock demo runs offline.

## Remaining empirical work

Independent paraphrase approvals are intentionally blank, actual model runs are pending, and no actual human ratings were fabricated. The project supplies the review gates, annotation forms, provider configuration and import commands to perform those stages. General enterprise claims additionally require a more varied corpus and a prespecified final evaluation beyond this synthetic benchmark.

## Corrected defect: two rubric dimensions were the same variable

The offline judge originally computed

```python
values = [coverage, support, coverage, float(question["topic"] in answer.lower())]
```

so `correctness` and `completeness` were the identical quantity in every row
(540 of 540). The design matrix was therefore rank deficient, the two
coefficients split arbitrarily between the duplicated columns, and the fitted
model looked considerably better than the design intended.

The judge now derives the two dimensions from different questions. Fields are
extracted from the answer (approver, deadline, limit, procedural step) and
compared with the fields asserted by the required claims:

* `completeness` — which required fields the answer states at all;
* `correctness` — whether the fields it states carry the right value.

An omitted condition is now incomplete but correct; a stated wrong approver is
now complete but incorrect. Regression tests in `tests/test_pipeline.py`
(`DimensionIndependenceTests`) fail if the two dimensions collapse again.

Effect on the reference demonstration (simulated ratings):

| Method | Brier before | Brier after |
|---|---:|---:|
| quality_only | 0.07687 | 0.10889 |
| consistency_only | 0.07388 | 0.07388 |
| calibrated_quality_only | 0.00795 | 0.01006 |
| ccri | 0.00691 | 0.00733 |

The weaker raw-quality baseline is the honest one. Calibration carries most of
the gain, and the paired CCRI-minus-calibrated-quality interval still crosses
zero: −0.00272 [−0.00765, +0.00044].

## Deployment layer added

`freeze`, `score` and `drift` stages were added after the original validation.
Coverage of the conformal sets was measured on the untouched held-out partition
rather than asserted. See `docs/DEPLOYMENT.md`.
