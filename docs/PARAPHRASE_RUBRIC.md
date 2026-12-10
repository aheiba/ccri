# Paraphrase review rubric — v2

**Status:** pre-registered before the second review round. Written 10 December 2026.

**Why this revision exists.** The first round produced two independent human reviews of all
120 paraphrases. Raw agreement was 0.72 and Cohen's κ was **0.303**, below the 0.60 floor set
in `PROTOCOL.md`. That floor is defined to trigger a rubric revision and a fresh round, not a
post-hoc relabelling. This document is that revision, and it was written before the second
round so the standard is fixed in advance.

**What changed.** The rubric said paraphrases must keep "intent, scope, conditions and
answerability". That is not enough to decide borderline pairs: two careful readers applied it
and reached different verdicts on 25 of 120 pairs. Version 2 replaces the general instruction
with five explicit rules and a default for doubt.

**Scope.** Rules apply to the 120 paraphrases of the CivicActions question set. The 46 pairs
that failed round one are re-reviewed under v2; the 74 that passed are not re-opened.

---

## The decision

For each pair, answer one question: **could a reader who saw only the paraphrase ask the same
thing the original asks, and expect the same answer?**

- **Approve** when the paraphrase picks out the same question.
- **Reject** when it picks out a different one, however slightly.
- **When the rules do not settle it, reject.** Ambiguity is a defect in the paraphrase, not a
  reason to give it the benefit of the doubt.

---

## The five rules

### Rule 1 — No assumed values

A paraphrase must not introduce a unit, currency, date, duration or numeric value that the
original does not state, even when the source document would supply it.

Reject: `Q032 v1` turns "the introductory period" into "their first 90 days", and
`Q045 v2` turns "a pay period ending the 15th" into "the first semi-monthly period".
`Q006 v2` adds the currency, `Q035 v1` adds the word "rate".

*Reason.* Substituting a value presumes a definition. If the corpus defines the introductory
period as 90 days, the question about "the introductory period" tests whether the system reads
the definition; the question about "90 days" does not.

### Rule 2 — The scope must be identical

Keep the same subject, the same benefit, the same leave type and the same population. Widening
or narrowing is a rejection in both directions.

Reject: `Q017 v1` and `v2` widen "vacation" to "time off" and "leave"; `Q053 v1` widens "laid
off" to "termination"; `Q053 v2` widens it to "employment ends"; `Q059 v1` widens "ChatGPT" to
"generative AI tools"; `Q059 v2` widens it to "AI chatbots"; `Q011 v1` narrows "immediate
family" to "parent, spouse or child"; `Q009 v1` narrows scope by naming Unanet.

*Reason.* A wider question has a different answer space. "How is vacation logged" and "how is
leave logged" can differ in the same document.

### Rule 3 — Qualifiers survive

Every word that restricts the question must appear, or be reproduced by an equivalent
restriction: *written*, *US*, *Canadian*, *ergonomic*, *home office*, *per occurrence*,
*during probation*.

Reject: `Q010 v2` drops "written"; `Q043 v2` drops the US scope from the stipend; `Q057 v2`
drops both "ergonomic" and "home office".

### Rule 4 — The answer type is preserved

A question about an amount stays a question about an amount. A question about a process does
not become a question about an actor. A requirement does not become a yes/no.

Reject: `Q031 v1` asks what must be completed instead of when a new hire can start;
`Q032 v2` changes "what happens to the stipend" into "can the company take it back";
`Q039 v1` turns "what is required" into "does it need approval"; `Q036 v1` turns "where are
questions directed" into "who answers them".

*Reason.* A different interrogative invites a different sentence from the system, and the
consistency measure would then compare answers to two different questions.

### Rule 5 — No added specificity

Do not add a detail the original does not carry: a tool name, a frequency, a condition.

Reject: `Q011 v2` adds "per occurrence"; `Q009 v1` adds "Unanet".

*Reason.* An added detail is a small scope change, and Rule 2 already forbids it. It is stated
separately because it is easy to miss when the added word feels helpful.

---

## What is allowed

These do not change the question and must not be rejected:

- **Abbreviations and expansions of the same term.** "PIP" for "performance improvement plan".
- **Synonyms of the same referent.** "time off" for "vacation" is *not* a synonym; "annual
  leave" for "vacation" is.
- **Word order, voice, and grammatical subject.** "How do I submit…" and "How is a claim
  submitted…" ask the same thing.
- **Register.** "What does the company pay" and "what is reimbursed" are the same question when
  the referent is the same.
- **Removing a redundant phrase** that adds no restriction.

---

## How to decide, in order

1. Is the **answer type** the same? If not, reject (Rule 4).
2. Is the **scope** the same population and the same thing? If not, reject (Rule 2).
3. Did any **qualifier** disappear? If so, reject (Rule 3).
4. Was any **value, unit or currency** introduced? If so, reject (Rule 1).
5. Was any **detail** added? If so, reject (Rule 5).
6. Still unsure? **Reject**, and write what made it unclear.

---

## Recording

Each decision is written with the reviewer's own identifier, `1` for approve and `0` for
reject, and a note for every rejection. Round two fills the slot the reviewer was assigned;
no reviewer enters another person's decision.

Agreement for round two is reported as raw agreement and Cohen's κ over the pairs reviewed.
The 0.60 floor applies again: if round two lands below it, the rule set is revised once more
and the disagreement cases are reported as a finding about the task, not suppressed.

---

## What this revision does not do

It does not change which pairs are reviewed, does not change the questions, and does not
relax the requirement of two independent human approvals. It also does not decide whether a
paraphrase is *good*, only whether it is *the same question*. A paraphrase can be awkward and
still be approved, and a graceful one can be rejected.
