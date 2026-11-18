# Chapter 3: Research Methodology

> Dissertation-facing chapter. `docs/METHODOLOGY.md` remains the implementation
> map that traces each paragraph to a module; this file is the text that goes
> into the thesis. Prose is ~1,450 words excluding headings and equations,
> inside the 1,000–1,500 handbook limit.

## 3.1 Introduction

This chapter sets out how the Consistency-Calibrated Reliability Index (CCRI)
is constructed, validated and operated. It follows the handbook sequence —
approach, data, method, algorithm choice, strategy, limitations — and adds a
section the handbook does not require but the argument does: the conditions
under which a frozen index may still be trusted.

The design is quantitative and controlled. No quantity entering the index
depends on the researcher's interpretation: each is either computed from text by
a stated rule or recorded by an independent rater. The response is the unit
whose acceptability is predicted; the base question is the unit of inference,
because nine answers to one question are not nine independent observations.
Improvement over the baselines is tested, never assumed.

## 3.2 Research Approach

### 3.2.1 Working principle

A retrieval-augmented system takes a question $q$, retrieves passages
$D_q \subset D$, and generates an answer $a = f(q, D_q)$. Reliability is defined
operationally as the probability that a competent reviewer accepts $a$ under a
fixed rubric.

Three signal families are recorded for every answer. *Quality* describes the
answer on four rubric dimensions. *Consistency* describes the relation between
that answer and the other eight answers to the same question. *Integrity*
records whether the answer abstains and whether the retrieved evidence could
support it. References enter evaluation and annotation; they never enter
generation, and human outcomes never enter feature construction.

The pipeline runs in six stages: freeze corpus, questions, settings and split;
retrieve and generate three answers per wording; score quality; compute pairwise
semantic relations; collect independent blinded ratings; fit and evaluate the
calibrated index on question-disjoint partitions.

### 3.2.2 Working equations

Retrieval scores passages by cosine similarity between TF-IDF vectors of the
query and the chunk, with a dense-embedding alternative available through the
local model server. For a question with $n=9$ answers there are $n(n-1)/2=36$
unordered pairs. With $A(i,j)=1$ when the relation between answers $i$ and $j$
is compatible or a justified joint abstention:

$$
S_i=\frac{1}{n-1}\sum_{j\neq i} A(i,j)
$$

Contradiction, material-omission and abstention-mismatch rates use the same
denominator. Lexical cosine is computed separately and is never treated as a
semantic entailment test.

With $x_i=(Q_i,C_i)$ standardised on development questions only:

$$
\text{CCRI}_i=\sigma\!\left(\beta_0+\beta^{\top}z_i\right),
\qquad \sigma(z)=\frac{1}{1+e^{-z}}
$$

Because a probability is not by itself a measurement, every score is also
reported as a conformal prediction set. With nonconformity $s(x,y)=1-\hat p_y(x)$
and $\lceil\cdot\rceil$ the ceiling:

$$
\hat q=\text{Quantile}_{\lceil (n+1)(1-\alpha)\rceil/n}\{s_1,\dots,s_n\},
\qquad C(x)=\{y: s(x,y)\leq \hat q\}
$$

$C(x)$ contains the true label with probability at least $1-\alpha$ on unseen
questions, provided calibration and deployment questions are exchangeable. A
set holding both labels means the instrument abstains.

## 3.3 Research Methodology

### 3.3.1 Data collection

All primary data are generated in a controlled environment. No confidential
employer document is used. The corpus is synthetic but written to mirror real
internal policy: numbered clauses, explicit thresholds, named approvers and
conditions that change the correct action.

### 3.3.2 Corpus construction

Thirty documents cover fifteen enterprise topics, each as a policy and a
matching procedure, so that synthesis questions genuinely require two passages.
Every document carries a version, an effective date and a content hash, and the
hash is frozen with the run.

### 3.3.3 Question and paraphrase construction

Sixty base questions are written, fifteen in each of four categories: factual
lookup, procedural interpretation, multi-passage synthesis, and
insufficient-evidence cases where a justified abstention is the correct answer.
Each question has three wordings and three repetitions, giving 540 responses and
2,160 unordered comparisons.

Rewordings are constrained. Two people must independently confirm that a
candidate preserves intent, scope, conditions and answerability; both approvals
are recorded and the live configuration refuses to run without them. Automatic
topic and number screens are diagnostics, not approvals.

### 3.3.4 Human annotation

Raters score acceptance and the four dimensions blind, under the rubric in
`docs/ANNOTATION.md`, without seeing automatic scores or each other's work.
Agreement is reported as Cohen's $\kappa$ and raw agreement for every rater
pair, alongside the count of annotations, missing ratings and unresolved ties.
With two raters disagreements are adjudicated; with three, strict majority is
used. A tie stays excluded until a revised file resolves it.

### 3.3.5 Parametric explanation

The record for each response contains the question and variation identifiers,
the seed, the answer, the complete retrieved passages with document versions and
chunk offsets, retrieval similarities, and the model and settings metadata.
Quality contributes four dimensions in $[0,1]$; consistency contributes five
batch features: semantic consistency, contradiction rate, material-omission
rate, abstention-mismatch rate and lexical cosine. Citations and document
identifiers are stripped before any text measurement, so a correct answer is not
penalised for the marker that cites its source.

## 3.4 Suitable AI Approach

Sparse TF-IDF cosine retrieval is the reference implementation because it is
deterministic and auditable; dense embeddings through the local model server
provide the alternative. A retrieval model that is itself sensitive to wording
is appropriate here, because paraphrase sensitivity is the phenomenon under
test.

The language model answers from retrieved evidence only. The rubric judge is a
measured instrument rather than an oracle: its outputs are validated for range
and finiteness, its behaviour is reported, and its biases are treated as noise.
The offline heuristic exists so the software can be tested without model weights;
it is explicitly not evidence about judge quality.

Logistic regression is preferred to a flexible learner because the effective
sample is small, the relationship is expected to be close to monotonic, and the
coefficients can be inspected. L2 regularisation limits instability but cannot
solve low sample size, poor labels or domain shift.

## 3.5 Research Strategy

### 3.5.1 Baselines

Four models are compared on identical held-out rows: raw quality, raw
consistency, calibrated quality-only, and the full index. The calibrated
quality-only comparison isolates the value of consistency from the value of
calibration itself, which is the study's central claim. Raw consistency exists
to show that agreement alone cannot substitute for quality.

### 3.5.2 Validation design

The question split is frozen at 42 development and 18 held-out groups before any
rating outcome exists, stratified by category, with no question identifier
crossing partitions. Any model or threshold choice beyond the specified
implementation would require grouped development-only validation.

The primary comparison is the paired difference in mean question Brier score.
Whole held-out questions are resampled with replacement, retaining every answer
in a selected group and using the same resampled groups for all models. Brier,
reliability bins and expected calibration error are reported beside ROC AUC,
average precision and acceptance agreement at 0.5. The interval reflects
uncertainty over held-out questions conditional on the fitted model; it does not
include refitting, rater or judge uncertainty, and eighteen groups give limited
precision. Exploratory comparisons are not described as confirmatory tests.

### 3.5.3 Offline implementation

The demonstration runs end to end without network access or model downloads,
using a deterministic generator and simulated raters so that the software
behaviour can be tested. Its outputs are labelled as simulation wherever they
appear and are not evidence of human alignment.

## 3.6 Operating the Instrument

Human ratings fit and validate the index; they do not compute it. Once fitted,
the index is frozen into an artifact of coefficients, a scaler and one conformal
threshold. Scoring an answer then needs no rater, no network and no retraining.

Two frozen modes are maintained. The full mode uses all nine features and
therefore requires the batch of nine generations that consistency needs. The
quality mode uses the four quality dimensions and can score a single answer as
it arrives. The difference in held-out Brier between them is the measured price
of consistency, and it is reported rather than assumed.

A frozen index is only interpretable while the workload resembles the
calibration set. Monitoring therefore compares each incoming batch against the
frozen snapshot using the population stability index and a two-sample
Kolmogorov–Smirnov statistic, on every feature and on the score distribution.
Neither statistic needs labels, so monitoring is free. Three events void the
calibration and require a refit: a change to the judge model or prompt, a change
to the corpus, or a change to retrieval. A small audit sample re-estimates
calibration between full refits.

The instrument gates and prioritises; it does not replace review of high-stakes
answers. Where an answer would authorise a payment, an access grant or a
regulatory notification, an escalated set is a signal to route the case to a
person, not a licence to proceed automatically.

## 3.7 Limitations in Research Methodology

The synthetic corpus is narrow, clean and templated, and the number of
independent question groups is small; new questions can share topics and source
documents across partitions, so this validates neither enterprise deployment nor
unseen-domain performance.

The offline heuristic and the simulated raters share the same artificial
representation of the reference. Their apparent agreement, and the
demonstration's model performance, cannot establish validity with real people.
Live judges may prefer wording styles, miss contradictions, overreward
similarity or differ across model versions, and reference answers themselves
require independent checking.

The index is batch-dependent and incurs additional retrieval, generation and
pairwise-judge cost, and the current pair algorithm is quadratic in answers per
question. Labels may be missing or disputed, and consensus hides disagreement.
The coverage guarantee is marginal: it holds on average over exchangeable
questions, not for every individual answer. A high value means that answers like
the sampled ones were usually accepted; it does not certify every future answer
and says nothing about privacy, fairness or security.
