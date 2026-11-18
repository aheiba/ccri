# Chapter 3: Research Methodology — implementation mapping

This is an implementation protocol, not a completed dissertation chapter or a claim of collected human evidence. It follows the supplied chapter-heading framework, with corrected sequential numbering where the source duplicates section numbers. Describe the final actual data collection and outcomes in the dissertation after completing the empirical study.

## 3.1 Research Methodology

Use a quantitative, controlled experimental design. The unit held out for validation is a **base question**, not an individual generated answer. The response is the unit whose acceptability probability is predicted; questions are the dependence clusters for inference. The experimental factors are query wording and repeated execution under fixed corpus, retrieval and generation settings. The hypothesis is that consistency features add predictive information beyond quality alone. Improvement is tested rather than assumed.

RQ1 maps to the four quality dimensions and the acceptance rubric (`judge.py`, `docs/ANNOTATION.md`). RQ2 maps to three query variations, repeated runs and semantic relations (`dataset.py`, `consistency.py`). RQ3 maps to question-disjoint logistic calibration against human consensus (`human.py`, `analysis.py`). RQ4 maps to held-out baseline comparisons and paired cluster intervals.

## 3.1.1 Working principle

1. Freeze versioned policy/procedure documents, gold claims, approved query variants, settings and split.
2. Chunk and embed the corpus, retrieve top-k passages, generate three answers per query variation.
3. Score correctness, groundedness, completeness and relevance separately.
4. Compare every unordered answer pair within the same question. Distinguish repetitions from paraphrase comparisons and contradictions from omissions/abstentions.
5. Obtain independent, blinded human acceptance and dimension ratings. Preserve raw annotations and report disagreement.
6. Fit standardized logistic calibration on development questions. Evaluate four approaches on the same untouched held-out question groups.

Generation has access only to query and retrieved context. References enter evaluation and annotation, never generation. Human outcomes do not enter feature construction. Semantic consistency describes agreement and does not imply truth. A repeated wrong answer remains wrong.

## 3.1.2 Working Equation

Let q identify a question, v in {0,1,2} a wording, and r in {0,1,2} a repetition. Answer a(q,v,r) has quality vector Q = (correctness, groundedness, completeness, relevance). Each dimension is in [0,1].

For n=9 answers per question, there are n(n−1)/2=36 pairs. For response i and other responses j, let A(i,j)=1 when the relation is compatible or justified joint abstention, and 0 otherwise. Its semantic consistency is S_i = sum over j≠i of A(i,j)/(n−1). Contradiction, omission and abstention-mismatch rates use the same denominator. Lexical cosine is computed independently on answer word/bigram vectors and is never treated as a semantic entailment test.

Define C_i=(S_i, contradiction_rate, material_omission_rate, abstention_mismatch_rate, lexical_cosine). Fit z_i=(x_i−development_mean)/development_scale for x_i=(Q_i,C_i). CCRI_i = 1/(1+exp[−(β0+β·z_i)]). The quality-only calibrated model uses Q_i with the same fitting procedure. The objective is the weighted logistic loss with L2 regularization, fixed C=1 and no class weighting. Every development question has equal total sample weight, normalized to the number of rated development responses.

Two features can be correlated; coefficients are descriptive conditional associations. This model is deliberately small and interpretable. It does not guarantee monotonic increases with consistency or improved calibration in a new domain.

## 3.2 Data Collection

The supplied corpus contains 30 synthetic documents covering 15 enterprise topics. Sixty questions are evenly allocated to factual lookup, procedural interpretation, multi-passage synthesis and insufficient-evidence cases. Each question includes a reference answer, canonical required claims and evidence document identifiers. The reference is a synthetic annotation aid, not a source supplied to the generator.

Two curated candidate paraphrases accompany each base question. Two distinct people must independently confirm retained intent, scope, conditions and answerability for an empirical run. Automatic topic/numeric screens are shipped as diagnostics only. Approvals are recorded in `paraphrase_review.csv`; live configuration requires both. Rejected candidates must be rewritten and rechecked before corpus freezing.

Generated records include question/response IDs, variation, repetition, seed, time, answer, complete retrieved passages, document IDs/versions/hashes, chunk offsets, retrieval similarities and model/settings metadata. Each run freezes the corpus, questions, rubric prompts, source hashes, environment versions and split. Installed Ollama model digests are recorded when applicable. Logs and outputs retain raw annotations; ties are listed rather than silently resolved.

The synthetic smoke test needs no human participants. For actual primary human data collection, follow the university's existing ethics/consent procedures before recruitment, use pseudonymous rater IDs and restrict access to raw annotations. This software neither issues university approval nor contacts participants.

## 3.3 Parametric explanation for the data collection

| Parameter | Full demonstration | Rationale |
|---|---:|---|
| Corpus | 30 documents / 15 topics | Paired policy and procedure passages |
| Question groups | 60, with 15 per type | Balanced controlled task coverage |
| Query variations | 3 | Base plus two candidate paraphrases |
| Repetitions | 3 per variation | Separate stochastic instability from wording sensitivity |
| Responses | 540 | 60 × 3 × 3 |
| Pair comparisons | 2,160 | 60 × choose(9,2) |
| Chunk size / overlap | 90 / 15 words | Transparent configurable chunking |
| Retrieval top-k | 4 | Allows policy/procedure synthesis |
| Generator temperature | 0.4 | Fixed and logged; mock uses seeded faults instead |
| Judge temperature | 0 | Reduce, not eliminate, judge variability |
| Development / test | 42 / 18 questions | Category-stratified 70/30 split |
| Simulated raters | 3 | Demonstrates majority and agreement code only |
| Bootstrap | 500 demo; 2,000 human config | Seeded, paired question-level resampling |

The small smoke test has 12 question groups, 108 responses and 432 pairs. Do not use its four held-out questions to support statistical claims. Fault injection frequencies in mock mode are invented controls and cannot estimate enterprise prevalence. TF-IDF is fitted to the complete known retrieval corpus, which is available at deployment; the outcome calibrator and scaler are fitted to development answers only.

## 3.4 Statistical Inference

Freeze the split before annotation outcomes exist. Within the development partition, use the predefined logistic model and fixed threshold 0.5. Any model/threshold selection beyond this implementation requires grouped development-only validation. Keep the final test partition untouched until choices are fixed.

Report Cohen's kappa and raw agreement for every rater pair over shared response IDs. Report the number of annotations, unmatched or missing ratings, tied responses and final consensus counts. With two raters, disagreements need adjudication; with three or more, strict majority is used. A tie remains excluded until a revised annotation file resolves it. Selection from missing or disputed annotations can bias evaluation and must be described.

Compare raw quality, raw consistency, calibrated quality and full CCRI using identical held-out rows. Report Brier score, reliability bins and ECE alongside ROC AUC, average precision and acceptance agreement at 0.5. Do not call Brier a pure calibration measure. Do not substitute repeated answers for independent sample size.

The primary paired comparison is CCRI-minus-baseline mean question Brier. Bootstrap whole held-out questions with replacement, retaining every answer in each selected group. Use the same resampled groups for all models. The percentile interval reflects uncertainty over held-out questions conditional on the trained model. It does not include refitting/training, human-rater or judge uncertainty, and 18 groups provide limited precision. Multiple exploratory comparisons should not be described as confirmatory significance tests without a prespecified plan.

## 3.5 Mathematical Calculations

Brier = mean over responses of (predicted_acceptability−human_label)². The primary macro version first averages within each question, then across questions. With complete balanced annotation these values coincide; with missing labels they can differ.

For a reliability bin, plot the mean predicted score against observed acceptance frequency and retain its count. ECE is the sum of bin_count/total_count multiplied by the absolute bin prediction–acceptance gap. Five equal-width bins include scores exactly 0 and 1. Sparse bins remain unstable.

Cohen's kappa = (observed_agreement−chance_agreement)/(1−chance_agreement). Identical constant labels produce undefined kappa and are recorded as null with raw agreement still visible. ROC and average precision are marked undefined when the held-out labels have only one class.

## 3.6 Suitable AI Approach

### 3.6.1 Research Strategy

Start with deterministic offline testing to establish software behavior. Then use a local language-model generator, a separately configurable judge and dense embeddings. Obtain independent paraphrase review and actual human ratings. Compare the incremental value of consistency through the calibrated quality-only ablation. Report failed predictions and category differences, including appropriate refusals and stable false answers.

### 3.6.2 Selection of suitable algorithm

Sparse TF-IDF and cosine retrieval provide a simple reference implementation; Ollama embeddings provide a dense alternative. The language model answers from retrieved evidence, and a rubric-based judge supplies dimension scores and semantic pair categories. Logistic regression maps these features to acceptance probabilities with explicitly exported coefficients, avoiding an unnecessarily complex black-box calibrator at this sample size.

### 3.6.3 Justification for selection

The design isolates quality from consistency, preserves inspectable evidence and tests probability estimates against independently collected outcomes. It minimizes setup for the demonstration and keeps live models interchangeable. L2 regularization limits coefficient instability but cannot solve low sample size, poor labels or domain shift. The four baselines determine whether any gain is due to calibration alone or the added consistency signals.

## 3.7 Limitations in Research Methodology

The synthetic corpus is narrow, clean and templated, with a small number of independent question groups. New questions can share topics and source documents across partitions. Consequently this validates neither enterprise deployment nor unseen-domain performance. An unseen-topic study needs topic-based splitting, more topics and independent document sources.

Mock quality and relation algorithms are canonical-text heuristics, and the simulated raters share the same artificial reference representation. Their apparent agreement and the demo's model performance cannot establish validity with actual people. Live judges may prefer wording styles, miss contradictions, overreward similarity or differ across model versions. Reference answers also require independent checking.

CCRI is batch-dependent and incurs extra retrieval, generation and pairwise-judge cost. The current pairwise algorithm is quadratic in answers per question. Labels may be missing or disputed, and consensus hides some disagreement. Reliability plots depend on bins. Bootstrap intervals condition on a single development fit. Future work should assess judge sensitivity, actual expert agreement, topic/domain transfer, retrieval failures and computational cost using prespecified development experiments.
