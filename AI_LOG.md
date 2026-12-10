# AI Log

Every time I rejected or corrected an AI tool's output while building TripTrailer: what it did, what I changed and why, and the commit with the fix.

| # | Date | What the AI suggested | What I changed and why | Commit |
|---|---|---|---|---|
| 1 | 2026-12-10 | Lawyers could only answer covered / partial / not covered, and a scene had a single "unclear" status for any disagreement. | Lawyers must still pick a side but can flag `depends_on` (a trip detail decides it) and `wording_unclear` (the clause is vague). Scenes now have 8 outcomes, so the user sees *why* an answer is uncertain: lawyers disagree (Disputed), wording is vague (Vague policy), or it depends on their own actions (Depends on you). The code payout also decides covered vs partial, and a contradiction is shown as "Couldn't verify" instead of being settled silently. | [2c17939](https://github.com/AGJF/triptrailer/commit/2c17939) |
