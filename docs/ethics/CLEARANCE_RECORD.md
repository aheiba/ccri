# Research ethics — clearance record

This file is the audit trail for the ethics position of the study. It records what was submitted, what the
supervisor replied, and what that reply does and does not cover.

## 1. What was submitted

- Form: `Research Ethics Clearance form-Ahmed_Heiba.docx` (two pages, signed by the student, dated 28/11/2026),
  kept outside this repository alongside the blank university template.
- The form describes three stages:
  1. **Paraphrase review** — two independent reviewers confirm that each rewording keeps the meaning of its
     question. Decisions recorded against pseudonymous IDs.
  2. **Data generation** — the questions are answered by a RAG pipeline over the public CivicActions Guidebook
     corpus using the DeepSeek API. No human participants.
  3. **Human rating** — two raters independently judge a sample of the generated answers.

## 2. The supervisor's reply (received 3 December 2026)

> Dear Ahmed,
> This would suffice and appear reasonable for a Master's project. Stage 2 would not normally require separate
> human-participant clearance, as it involves only public data and an AI API.
> However, if you are planning to publish this work, please ensure that formal approval is obtained from the
> involved parties before commencing these activities and keep it on record.

## 3. What this settles

- **Stage 2 (the machine run) is not waiting on ethics.** It may be executed now: public corpus, public API,
  no human participants.
- **The form on file is the clearance document for the stages that involve people** (Stages 1 and 3), on the terms
  it states: an information sheet and a signed consent form for every reviewer and rater, pseudonymous IDs only,
  raw sheets stored on one password-protected machine, aggregate reporting, raw data deleted after the programme.

## 4. What it does not settle

- It is a supervisor's written endorsement, not a Research Committee decision. If the institution issues a formal
  approval document, it is added here.
- **Publication:** before any publication, formal approval must be obtained from the involved parties and kept on
  record. Concretely: the institution, the corpus maintainers if their licence so requires (CivicActions Guidebook
  is CC BY 4.0 — attribution, not permission), the API provider's terms, and every reviewer and rater via the
  consent form they sign.

## 5. Operational rules that follow

1. No rating or review is collected before that person's consent form is signed and filed.
2. No personal data enters the repository, the run manifests or the exported results — IDs are `R1`, `R2`,
   `P1`, `P2`.
3. A run that bypasses the paraphrase gate is flagged `gate_bypassed: true` in its manifest and is labelled
   `SMOKE TEST` in the interface; it is never reported as a result.

## 6. Provenance

| Item | Detail |
| --- | --- |
| Form version | `Research Ethics Clearance form-Ahmed_Heiba.docx`, dated 28/11/2026 |
| Supervisor reply | email, 3 December 2026, quoted verbatim above |
| Recorded on | 3 December 2026 |
