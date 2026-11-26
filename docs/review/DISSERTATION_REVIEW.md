# Dissertation review — `Ahmed_Heiba_Dissertation.docx`

Audited against the copy dated 26 October 2026 (SHA-256 `8ced93d2…`), checked
against the *Dissertation Handbook* (22 pp.) and *Dissertation Format
guidelines.docx*. If the Word file has been edited since, re-check the items
marked *verify*.

This document is about the **thesis file**, not the code. The two are separate
artefacts with separate requirements, and only the file is submitted.

---

## A. Blocking — cannot be submitted as it stands

| # | Item | Evidence | Action |
|---|---|---|---|
| A1 | Chapters 3, 4 and 5 absent | Document ends at References; the table of contents jumps from 2.13 to References | Chapter 3 now exists as `docs/CHAPTER_3_DISSERTATION.md`; 4 and 5 depend on real data |
| A2 | Abstract is a placeholder | The literal text `[Abstract to be completed after the full study is finished.]` | 200–250 words with the design and the target sample |
| A3 | Length | 6,308 words against 8,000–10,000 | see the budget in section F |
| A4 | Front matter incomplete | No List of Figures, List of Tables, or Appendix — all required by Handbook §2 | add all three |
| A5 | No tables or figures | zero `<w:tbl>` and zero `<w:drawing>` in the body | "Table 2.1" is seven paragraph lines; build real tables |
| A6 | Header and footer | header holds only the university logos, no short title; footer is `Page \| 9` only | Handbook §2.8: header = short title; footer = name, module code, page |
| A7 | Ethics clearance not evidenced | the design needs two human raters | Handbook §5.1 makes approval mandatory **before** collection |
| A8 | Approval-of-submission form | not present | Handbook §4.2.1: a missing form is an automatic redo |

---

## B. Academic integrity — fix immediately

| # | Item | Location | Fix |
|---|---|---|---|
| B1 | Sci-Hub URL in a reference | Cohen (1960), `https://www.sci-hub.in/…` | replace with `https://doi.org/10.1177/001316446002000104` |
| B2 | Reference dated 2027 | Shao et al. (2027), *Expert Systems with Applications* 332 | cite as in press with its online date, or remove |
| B3 | "Twenty-two journal articles" | §2.1 | the count holds (22 journal, 17 conference, 2 preprint); keep it, and keep preprints labelled |
| B4 | Access dates inconsistent | some entries carry `(Accessed: 22 October 2026)`, others none | apply consistently |
| B5 | Turnitin | Handbook §3.7 | below 40% overall, below 3% per source |

---

## C. Format deviations

| # | Item | Detail | Fix |
|---|---|---|---|
| C1 | Heading colour | the template asks for blue; the document uses `#000000` | set the colour, or get written confirmation that black is accepted |
| C2 | Heading size | most headings 13 pt; §2.2 and §2.3 are 14 pt | standardise |
| C3 | Font family names | runs use `Times New Roman Bold` and `Times New Roman Regular` as family names | use `Times New Roman` plus the bold attribute; the current form breaks substitution on other machines |
| C4 | Body wrapped in one content control | a single `<w:sdt>` encloses the whole body, which is why scripting sees 37 paragraphs instead of 294 | unwrap before the final build |
| C5 | Table of contents stale | References listed at p21; no entries for 3–5 | update fields after the content is final |
| C6 | Spacing conflict between the two guides | Handbook 1.5, template 1.15 | the file follows the Handbook; get the supervisor's confirmation in writing |
| C7 | Cover award wording | says "Master in Data Science"; the template says "Master of Artificial Intelligence and Machine Learning" | *verify* which is correct for the cohort |
| C8 | Dates disagree | cover `Oct,2026`; declaration `25/10/2026`; submission `26/10/2026` | harmonise |

---

## D. Content

| # | Item | Fix |
|---|---|---|
| D1 | Typo "synthesis twelve studies" (§2.10) | "synthesises" |
| D2 | RQ4 promises comparison with "existing evaluation methods" but RAGAS and ARES are never run | either run a RAGAS baseline or narrow RQ4 to a calibrated quality-only baseline |
| D3 | 18 features and 60 base questions | the effective sample is small; pre-specify a core of about eight features, or raise the base-question count, or use nested cross-validation |
| D4 | Rating 540 answers with two raters | pre-specify a stratified sample and justify it; the harness defaults to 35% |
| D5 | §1.8 uses future tense for Chapters 3–5 | rewrite once the chapters exist |

---

## E. What the review found that is genuinely strong

1. The title names the construct, the method and the validation, and does not
   over-claim.
2. Chapter 2 concedes the prior art — CQC-RAG, semantic entropy, SAJA, ARES — and
   narrows the contribution to the increment after calibration. That is the
   hardest part of an MSc chapter and it is done well.
3. The research-gap section says a null result is publishable. That is the mark of
   a study rather than a pitch.
4. Citation coverage is complete: every in-text citation appears in the reference
   list and every listed reference is cited.
5. Formatting basics already correct: justified text, 1.5 spacing, 12 pt Times
   New Roman body, page numbering.

---

## F. Word budget

| Section | Target |
|---|---|
| Abstract | 220 |
| Ch1 Introduction | 1,380 (now 1,411) |
| Ch2 Literature Review | 3,250 (now 3,305) |
| Ch3 Methodology | 1,480 |
| Ch4 Findings and Discussion | 2,100 |
| Ch5 Conclusion and Recommendations | 1,050 |
| **Total** | **9,480** |

Headroom is about 500 words. Chapter 4 should not exceed 2,300.

---

## G. Suggested order of work

1. Fix B1 and B2 — ten minutes, and they are the only items that could be read
   as misconduct.
2. Merge `docs/CHAPTER_3_DISSERTATION.md` into the Word file, then rebuild the
   table of contents.
3. Fix C1–C4 and C8 in one formatting pass, at the very end, so the fixes are not
   undone by later edits.
4. Write the abstract last, once Chapter 4 has numbers.
5. Run Turnitin before the first draft goes to the supervisor, not after.
