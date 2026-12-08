# Chapter 3: Research Methodology

> Dissertation-facing chapter, written against the code at `fa17762` (the
> `feature/deepseek-civic` head). Prose is ~1,470 words excluding headings and
> equations, inside the 1,000–1,500 handbook limit.

## 3.1 Introduction

This chapter sets out how the Consistency-Calibrated Reliability Index (CCRI) is
constructed, validated and operated. It follows the handbook sequence — approach,
data, method, algorithm choice, strategy, limitations — and closes with the
conditions under which a fitted index may still be trusted.

The design is quantitative and controlled. No quantity entering the index depends
on the researcher's interpretation: each is either computed from text by a stated
rule or recorded by an independent rater. The answer is the unit whose
acceptability is predicted; the base question is the unit of inference, because
nine answers to one question are not nine independent observations. Improvement
over the baselines is tested, never assumed.

## 3.2 Research Approach

### 3.2.1 Working principle

A retrieval-augmented system takes a question $q$, retrieves passages
$D_q \subset D$ from a frozen corpus, and generates an answer $a = f(q, D_q)$.
Reliability is defined operationally as the probability that a competent reviewer
accepts $a$ under a fixed rubric.

Three signal families are recorded. *Quality* scores the answer on four rubric
dimensions against a reference answer. *Consistency* relates the answer to the
other eight answers to the same question, and is split into agreement with
repetitions of the same wording and agreement with the other wordings. *Integrity*
records whether the answer abstains and whether a refusal was justified.

Corpus, questions, generation settings and the analysis split are frozen before
any rating outcome exists. A run whose paraphrase review is incomplete is marked a
smoke test and cannot be reported as a result.

### 3.2.2 Working equations

Each answer receives four judge scores in $[0,1]$, giving the quality vector $Q_i$.
For the nine answers to one base question, similarity to peers is computed from
the answer vectors:

$$
S^{\text{within}}_i=\frac{1}{n_w}\sum_{j\in W(i)}\cos(a_i,a_j),
\qquad
S^{\text{across}}_i=\frac{1}{n_a}\sum_{j\in P(i)}\cos(a_i,a_j)
$$

where $W(i)$ are the repetitions of the same wording and $P(i)$ the answers to the
other wordings. The two are reported separately because a model can be perfectly
stable under repetition and unstable under paraphrasing, and that case is the
subject of the study.

Four models are compared on identical held-out questions:

$$
\text{quality}=\bar Q_i,\qquad
\text{calibrated quality}=\sigma(\beta_0+\beta^{\top}Q_i),\qquad
\text{CCRI}=\sigma(\beta_0+\beta^{\top}[Q_i,C_i])
$$

The estimand is the paired difference in Brier score, a proper score for a
probability:

$$
\Delta=\text{Brier}(\text{CCRI})-\text{Brier}(\text{calibrated quality}),
\qquad
\text{Brier}=\frac{1}{n}\sum_i (p_i-y_i)^2
$$

A calibrated probability is still one number, so each model also produces a
prediction set. With nonconformity $s_i=|y_i-p_i|$ and threshold $\hat q$ the
$(1-\alpha)$ quantile on a calibration half of the questions:

$$
C(x)=\{y: |y-\hat p(x)|\leq \hat q\}
$$

Coverage is measured on the other half, which was not used to choose $\hat q$. A
set of size two means the instrument declines to decide.

## 3.3 Research Methodology

### 3.3.1 Data collection

Two corpora are supported by the same pipeline. The shipped synthetic corpus has
thirty policy documents across fifteen enterprise topics, each as a policy and a
matching procedure; it exists so the software can be tested without network access
or model weights. The live study uses the CivicActions Guidebook, a public policy
corpus under CC BY 4.0, cloned at a pinned commit so that the documents and their
hashes are the same on any machine and any day. The converted documents carry the
pinned commit as their version, so a frozen run manifest records exactly which
guidebook text produced which answer.

The second corpus matters methodologically: synthetic policy text is cleaner and
more templated than anything an organisation holds, and it flatters any method
that leans on lexical overlap.

### 3.3.2 Corpus and question construction

Documents are chunked at 250 words with a 40-word overlap for the guidebook and at
90 words with a 15-word overlap for the synthetic corpus; four passages are
retrieved per query. Sixty base questions are written, fifteen in each of four
categories: factual lookup, procedural interpretation, multi-passage synthesis,
and questions the corpus cannot answer. Each base question has a reference answer
and the claims a judge may check, plus two paraphrases.

Rewordings are constrained. Each candidate must be confirmed by two independent
reviewers that it preserves intent, scope, conditions and answerability; both
approvals are recorded, and the live configuration refuses to run without them.
Three repetitions per wording at non-zero temperature make run-to-run variance
exist and let it be separated from paraphrase variance.

### 3.3.3 Human annotation

Raters score acceptance blind, using the rubric in `docs/ANNOTATION.md`, without
seeing automatic scores or each other's ratings. Agreement is reported as Cohen's
$\kappa$ with raw agreement. With two raters disagreements are adjudicated; with
three, strict majority. A tie stays excluded until a revised file resolves it, and
every drop is counted rather than silently removed.

The ethics position is recorded in `docs/ethics/CLEARANCE_RECORD.md`: the
supervisor's written reply of 3 December 2026 treats the machine run as involving
no human participants, and the clearance form on file governs the stages that do.
Publication would require formal approval from the involved parties.

### 3.3.4 Parametric explanation

Each response records the base question, wording, repetition, seed, answer text,
the retrieved passages with document identifiers and offsets, retrieval
similarities, judge scores with model and settings, the consistency features and
the label. Citations and document identifiers are stripped before text measurement,
so a correct answer is not penalised for the marker that cites its source.

## 3.4 Suitable AI Approach

Two provider families are supported. The offline mock generator and heuristic
judge exist so the pipeline can be exercised without network access; they are
explicitly not evidence about model behaviour. The live configuration uses the
DeepSeek API for both generation and judging, at temperature 0.7 for generation and
0 for judging, with bounded retries and a concurrency limit.

The judge shares a model family with the generator, which makes its scores
non-independent. This is declared as a limitation rather than corrected.

Logistic regression is preferred to a flexible learner because the effective
sample is small, the relationship is expected to be close to monotonic, and the
coefficients can be inspected. Regularisation limits instability but cannot repair
low sample size or poor labels.

## 3.5 Research Strategy

### 3.5.1 Models compared

Four models are compared on identical held-out rows: raw quality, raw consistency,
calibrated quality-only, and the full index. The calibrated comparison isolates the
value of consistency from the value of calibration itself, so calibration is never
credited to the index. Raw consistency exists to show that agreement alone cannot
substitute for quality.

### 3.5.2 Validation design

The question split is stratified by category, set at 70/30, and frozen before
rating outcomes exist: forty-two development questions and eighteen held-out ones,
with no question identifier crossing partitions. Discrimination is reported as ROC
AUC and average precision, probability quality as Brier score and expected
calibration error, and agreement rate at a 0.5 threshold.

Every metric carries an interval from a bootstrap that resamples base questions,
using the same resamples for all models and comparing each against the full index.
The decision rule is fixed in advance: an interval entirely below zero means
consistency adds value, entirely above zero means it hurts and is reported, and an
interval spanning zero means no detectable difference at this sample size.

## 3.6 Operating the Instrument

Human ratings fit and validate the index; they do not compute it. `freeze` writes
the fitted model to a file with its feature order, scaler, coefficients and
provenance. `score` applies that file to a later batch without any rater. `drift`
compares a reference batch with a current one, feature by feature, using the
Kolmogorov–Smirnov statistic.

The artifact records what it was fitted on, because that is what voids it: a change
to the judge model or prompt, to the corpus, or to retrieval leaves the
coefficients uncalibrated, whatever the score says. Monitoring detects a corpus or
retrieval change without labels; a judge change must be recorded by the operator.
A minimum number of labelled answers is required before freezing, so an artifact
cannot be produced from a sample too small to support it.

The instrument gates and prioritises. Where an answer would authorise a payment, an
access grant or a regulatory notification, an ambiguous set means route the case to
a person, not proceed.

## 3.7 Limitations in Research Methodology

The number of independent base questions is small, so all inference is at question
level and the intervals are wide by construction. The split is by question, not by
topic, so a subject may appear in both partitions; this limits claims of
generalisation to unseen documents.

The judge shares a model family with the generator, so its scores are not
independent measurements and are not treated as a substitute for human judgement.
Paraphrases are authored and hand-verified rather than crowd-sourced, which limits
how far they represent real user phrasing. The demo runs on a mock provider with
simulated raters: it demonstrates that the software works and is not evidence about
human agreement.

Finally, the coverage guarantee is marginal — it holds on average over exchangeable
questions, not for every answer — and a high index value means that answers like
the sampled ones were usually accepted. It does not certify every future answer,
and it says nothing about privacy, fairness or security.
