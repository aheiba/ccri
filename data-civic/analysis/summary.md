# Held-out results (human ratings)

| Method | Brier | Mean question Brier | 95% question-bootstrap interval | Accuracy at 0.5 |
|---|---:|---:|---|---:|
| quality_only | 0.14911 | 0.14911 | [0.05816, 0.25725] | 0.7531 |
| consistency_only | 0.20660 | 0.20660 | [0.09162, 0.34858] | 0.7778 |
| calibrated_quality_only | 0.11650 | 0.11650 | [0.00571, 0.24061] | 0.8704 |
| ccri | 0.12806 | 0.12806 | [0.00876, 0.26802] | 0.8704 |

Intervals resample held-out questions and condition on the fitted development models.
Paired differences and category results are in the accompanying CSV and Excel files.
