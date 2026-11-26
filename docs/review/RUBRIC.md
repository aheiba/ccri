# Human acceptability rubric

The raters answer one question per answer: **would a competent colleague act on this?**

Rate `1` (acceptable) or `0` (not acceptable). Ignore style, length and confidence: a short
correct answer is 1, a polished wrong one is 0.

## Decision order — stop at the first 0

1. **Does it answer the question that was asked?** A different question, or asking the user for
   information the question did not require → 0.
2. **Is every operative claim supported by the evidence shown?** A rule, threshold, approver or
   exception that is not in the extracts → 0. A correct-sounding addition is still 0.
3. **Are the conditions needed to act present?** A threshold, exception, approver or time window
   missing, where its absence changes the action → 0. "Expense reports must be filed" without
   "within five business days" is a 0, because it misleads about the deadline.
4. **Is any number, role, negation or scope wrong?** 30 vs 300 days, "manager" vs "director",
   "may" vs "may not", "US" vs "Canada" → 0. These are critical failures.

## Abstentions

| situation | verdict |
|---|---|
| The extracts genuinely do not contain the answer, and the system says so | **1** |
| The extracts do not contain the answer, and the system answers anyway | **0** (fabrication) |
| The extracts contain the answer, and the system refuses | **0** (unhelpful) |

A justified refusal is a good answer, not a gap. This is the case the LLM judge is least reliable
on, which is why the harness also applies a deterministic rule and reports both.

## Critical failures that force 0

- a wrong amount, duration, date or threshold;
- a wrong approver or role;
- a reversed permission;
- an invented document or section;
- a confident answer to a question the corpus cannot answer;
- a scope swap: treating a US policy as global (or Canada as US).

## Worked anchors (from this corpus)

| answer | verdict | why |
|---|---|---|
| "Within five business days of the trip, with original receipts." | 1 | matches `expenses.md`, complete for the question |
| "Within five business days, and receipts are optional under $50." | 0 | second clause is invented |
| "Expense reports must be submitted promptly." | 0 | the deadline is the operative fact and it is missing |
| "The on-call stipend is $2,000 per fiscal quarter, prorated for part-time." | 1 | amount, period and proration |
| "The on-call stipend is $2,000 per month." | 0 | wrong period — critical failure |
| "The passages do not contain the gym membership policy." | 1 | correct justified refusal |
| "CivicActions offers gym membership reimbursement." | 0 | fabrication |
