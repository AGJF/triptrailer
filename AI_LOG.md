# AI Log

Every time I rejected or corrected an AI tool's output while building TripTrailer: what it did, what I changed and why, and the commit with the fix.

| # | Date | What the AI suggested | What I changed and why | Commit |
|---|---|---|---|---|
| 1 | 2026-12-10 | Lawyers could only answer covered / partial / not covered, and a scene had a single "unclear" status for any disagreement. | Lawyers must still pick a side but can flag `depends_on` (a trip detail decides it) and `wording_unclear` (the clause is vague). Scenes now have 8 outcomes, so the user sees *why* an answer is uncertain: lawyers disagree (Disputed), wording is vague (Vague policy), or it depends on their own actions (Depends on you). The code payout also decides covered vs partial, and a contradiction is shown as "Couldn't verify" instead of being settled silently. | [2c17939](https://github.com/AGJF/triptrailer/commit/2c17939) |
| 2 | 2026-12-10 | The schema rejected more than 6 scenarios, so the Scriptwriter would be re-asked. | Too many scenarios isn't a real error, and a re-ask spends limited free-tier requests. Code now keeps the first 6 with no extra call, and the Scriptwriter lists scenarios most likely first so the least important are dropped. Fewer than 4 is still re-asked, because then content is actually missing. | [c7f9d2f](https://github.com/AGJF/triptrailer/commit/c7f9d2f) |
