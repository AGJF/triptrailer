# Reader evaluation

How well the Reader turns a real policy PDF into a clause map, scored against hand-made checklists of 10 items per policy. Expected values were filled in by hand from each policy wording and checked against the PDF. Script: `eval/reader_compare.py`. Run on 2026-12-10 with Gemini 3.5 Flash Lite (fast) and Gemini 3.8 Flash (smart).

## Final design (D+): fast model copies texts in parallel chunks, smart model reads the numbers

| Policy | Plan | Pages | Score | Time | Smart calls | Fast calls | Clauses | Dropped |
|---|---|---|---|---|---|---|---|---|
| Singlife Travel (Feb 2026) | Plus | 57 | **10/10** ¹ | 263 s | 1 | 7 | 569 | 0 |
| FWD Travel (V6, Apr 2026) | Business | 47 | **10/10** ² | 119 s | 1 | 7 | 363 | 0 |

1. Includes 1 correct refusal: Singlife's summary table gives S$600 per article for baggage on Plus, but the clause text says S$700. The Reader left the per-article amount empty and recorded both numbers in `conflict_note` instead of guessing.
2. Includes 1 correct refusal: FWD's per-item baggage limits differ by item type (laptop, phone, jewellery, other items). The Reader left the per-item amount empty and listed each type's limit in `limits_note`. The first FWD run scored 8/10: it turned an index of defined words into fake definitions and lost the second paragraph of "Extreme sport" (AI_LOG #4); the fix brought it to 10/10.

## Designs that were measured and rejected (Singlife, Plus)

| Setup | Score | Time | Smart calls | Fast calls | What happened |
|---|---|---|---|---|---|
| A: smart model, one call | 0/10 | 640 s | 2 | 0 | Timed out twice; a 57-page clause map is too much output for one call |
| B: fast texts, fast numbers | 0/10 | 291 s | 0 | 5 | A whole-map re-ask hit the 65,519-token output limit |
| D: fast texts, smart numbers (no chunks) | 7/10 | 261 s | 1 | 3 | Numbers right, but unstable text pass (272 vs 146 clauses) dropped 3 sections |

**Takeaway:** copying text and reading jumbled plan tables are different skills. Splitting them between a fast and a smart model, and splitting the long copying job into parallel chunks, took the Reader from 0/10 to 10/10 on both real policies.
