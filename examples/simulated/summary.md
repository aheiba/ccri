# Held-out results (simulated ratings)

| Method | Brier | Mean question Brier | 95% question-bootstrap interval | Accuracy at 0.5 |
|---|---:|---:|---|---:|
| quality_only | 0.10889 | 0.10889 | [0.05896, 0.16220] | 0.8457 |
| consistency_only | 0.07388 | 0.07388 | [0.04619, 0.10177] | 0.9506 |
| calibrated_quality_only | 0.01006 | 0.01006 | [0.00095, 0.02454] | 0.9877 |
| ccri | 0.00733 | 0.00733 | [0.00027, 0.02046] | 0.9938 |

Intervals resample held-out questions and condition on the fitted development models.
Paired differences and category results are in the accompanying CSV and Excel files.

**SIMULATION ONLY: these outputs demonstrate software behavior and do not validate human alignment or enterprise performance.**
