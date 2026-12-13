# TripTrailer

**See what goes wrong on your trip, before it happens.**

TripTrailer turns a travel insurance policy PDF into an animated 2D movie of your own trip. Each scene shows something likely to go wrong, what the policy pays, the exact clause it comes from, and what to do at that moment to keep your claim valid. When the answer isn't certain, the scene says why: the agents disagree (**Disputed**), the wording itself is vague (**Vague policy**), or it depends on something you do on the trip (**Depends on you**).

## Problem & who it's for

Singapore travellers buy travel insurance but rarely read the policy wording, because the paperwork is too much. They only find out what is not covered when a claim is rejected. TripTrailer helps them understand their insurance better, so they can make better-informed decisions.

Generic summaries don't help, because they only turn long text into shorter text, so people who don't like reading still won't read it. Turning words into animated scenes helps people who skip long documents actually understand whether their insurance has gaps or other issues.

## Status

Works end to end on English, text-based Singapore travel policies in SGD. Tested on 2 real policies (Singlife Plus, FWD Business) and 1 fictional one (DemoSure). Scanned PDFs, other languages and other currencies are not supported.

## Demo

Video: [Watch the demo](https://youtu.be/4K9dMHJRSlU) — a recording of a real run. The on-screen badges label each part: LIVE or REPLAY, REAL POLICY or SEEDED, and INJECTED FAULT where a fault was forced on purpose.

No API key? Run it (below) and press **Watch a sample trip**: a recorded real run on the fictional DemoSure policy, with smart lawyers and a demo fault switched on (labels REPLAY · SEEDED · INJECTED FAULT). Trip: "Niseko 1 week with my 66-year-old mum, skiing on resort trails; we take a Grab to Changi for the flight." It shows the checker rejecting a made-up clause 9.9 and the lawyer retrying (Mum's fall on a marked trail, covered, you pay the $100 excess), a weather delay (partly covered, $100), a phone stolen from a ski lodge table (not covered: an unattended valuable) and an evacuation after a fracture (covered).

Sample trip chosen to exercise the policy's traps; best of 2 runs. The other run had a Disputed scene, but the Director's text failed validation twice, so every scene fell back to plain code-written text (fixed since: the valid parts are now kept, D36). The sample is a showcase; the evidence is the evaluation below. To see a debate scene live, try "skiing inside the resort but off the marked trails": it may show Disputed or Vague. With smart lawyers our eval got Vague, because both lawyers flagged the wording.

## How it works

**Core principle: never hide where an answer came from or how sure it is.**

| Agent | Job |
|---|---|
| Reader | Policy PDF → structured clause map |
| Trip parser | One-sentence trip description → structured trip profile |
| Scriptwriter | Trip + clauses → the most likely scenarios, with estimated costs |
| Advocate | The policyholder's best honest reading; must pick a side, and can flag vague wording or a trip detail it depends on |
| Insurer's lawyer | The insurer's strictest honest reading, with the same rules |
| Verifier (code, no LLM) | Checks every cited clause exists and every quote matches, computes payouts from the clause limits, and decides each scene's outcome |
| Director | Verified results → short scene text and scene kit choices for the movie (never numbers) |

### What a scene can show

| Outcome | Meaning |
|---|---|
| ✓ Covered | The policy pays everything except your excess |
| ◐ Partly covered | The policy pays some; you pay the rest (limit, excess or time blocks) |
| ✗ Not covered | The policy pays nothing |
| ? Depends on you | The answer hinges on something you do, e.g. skiing on marked trails |
| ⚖ Disputed | The two lawyers disagree; the app drafts a question for your insurer |
| ≈ Vague policy | Both lawyers say the wording itself is unclear, or the policy states two different numbers for the same limit (shown as "Policy gives two different limits"); the app drafts a question for your insurer |
| ! Couldn't verify | An agent's citation failed the check even after a retry, the lawyers said covered but the policy's numbers give $0, or no benefit clause was cited, so the answer is hidden rather than risk a wrong one |
| … Couldn't finish | A timeout or rate limit; the other scenes still play |

Every amount shows the estimate, limit and excess behind it, and every outcome links to the exact clause and page.

**Assumptions:** when the two lawyers agree the policy pays but one says "covered" and the other "partial", this is treated as a question about money, and the code's payout picks the label (D19). A rare case where part of a claim is excluded (for example one item in a bag) would therefore also count as agreement, and the payout would not show that exclusion.

**Prompt-versioned cache:** the Reader reads each policy once. Its clause map is cached under a key made from the PDF's hash, the chosen plan, the model and a hash of the Reader prompt, so editing the prompt automatically invalidates old results.

**Cost estimate:** every agent call is traced with its tokens and time, and shown with an "est. cost at paid-tier prices". The prices are the Gemini API's paid-tier list prices per 1M tokens, from https://ai.google.dev/gemini-api/docs/pricing, checked on 2026-12-10: Gemini 3.8 Flash (smart) $1.50 input / $7.50 output at the standard rate (its introductory price ends 31 Dec 2026), Gemini 3.5 Flash-Lite (fast) $0.30 input / $2.50 output. Thinking tokens count as output, as Google bills them. Development used the free tier; the evals and the recorded sample used the paid tier (cost shown in the crew roll). The figures are estimates at list prices, not invoices (D10, D28).

## Collaboration failure

**The failure: fast lawyers overreached on plain exclusions.** With the fast model, the Advocate sometimes argued past words that plainly applied. It claimed clause 4.1's $500 per-item limit for a phone it had just agreed was an unattended valuable (4.3 with the definition in 1.6), and argued around 1.3's plain words for Dad's daily diabetes medication ("the hospital stay is a separate acute event"), though 1.3 counts any medication in the 12 months before the trip.

**How it was detected:** the second agent caught it. The Insurer's lawyer said not covered, so the Verifier showed **Disputed**, with both arguments and a question for the insurer, instead of a wrong Covered. `eval/lawyer_compare.py` then measured it on three not-covered trap cases: fast lawyers overreached 4/18 times ([results](eval/lawyer_results.md)).

**How it was resolved:** honesty rules in the lawyer prompt (arguments may only rely on what the quoted words say; an exception only applies to its own clause), a code fix that stops showing the lawyers an empty add-on list, which had prompted an invented "winter sports add-on" argument (D20), and smart lawyers for runs that must be right: 0/18 overreaches. **Residue:** fast lawyers still overreach, so they are the cheap default and the smart model is used for the live demo.

**A second example: an information gap between agents.** The single-agent eval found that the lawyers never saw the policy's claim conditions, because only sections named "general exclusions/conditions" were passed on. Clause 8.3 (treatment over $2,000 needs pre-approval, except in an emergency) was invisible to them, so both agreed on Covered for a case that hinges on it. Fixed in D35: claim conditions now go to both lawyers.

**Demoed with an injected fault: the citation retry.** With `FORCE_FAULT=bad_citation`, the Advocate's first answer cites a clause that doesn't exist (9.9); the Verifier rejects it, the Advocate is re-asked with the Verifier's notes, and the scene plays ✗ → retry → ✓. This fault is forced on purpose (labelled INJECTED), so it shows the mechanism, not a failure the model made on its own.

## Validation

| What | How | Result | Label |
|---|---|---|---|
| Reader on real policies | 10 hand-checked items per policy (amounts, excesses, exclusions, definitions), `eval/reader_compare.py`, [results](eval/reader_results.md) | Singlife Plus **10/10**, FWD Business **10/10**; rejected designs scored 0/10, 0/10 and 7/10 | REAL |
| Single agent vs multi-agent | 13 human-labelled DemoSure cases, 3 runs each: one smart call given the whole policy vs the debate + Verifier on the same scenario, `npm run eval`, [results](eval/agents_results.md) | Strict score (outcome equals the label): single **30/39** (US$0.53), multi with smart lawyers **24/39** (US$1.26), multi with fast lawyers 25/39 (US$0.14). Arguable cases shown as uncertain: single **6/15**, multi-smart **12/15**, multi-fast 9/15. Payouts right on every labelled case in all three; no invalid citation shown | SEEDED |
| Lawyer honesty, fast vs smart (D20) | Not-covered trap cases from the human-labelled `eval/ground_truth.yaml`, 3 runs each, debate step only, `eval/lawyer_compare.py`, [results](eval/lawyer_results.md) | Fast: 5/9 scenes correct, 4/18 lawyer overreaches. Smart: 9/9, 0/18, at about 9x the cost | SEEDED |
| Verifier and payout maths | 40 pytest cases written from the policy wording (excess first, time blocks, age caps, plan tables, conflicts) | All pass (200 backend tests in total) | SEEDED + REAL policy numbers |
| Invalid citation recovery | `FORCE_FAULT=bad_citation`: the Advocate's first answer cites a clause that doesn't exist | Rejected by the Verifier, re-asked, recovered; the scene plays ✗ → retry → ✓ | INJECTED |
| Offline sample | `runs/sample/` replayed with no API key | Plays end to end with no API key | REPLAY |

**What multi-agent buys, and what it costs.** On the strict score it did not buy accuracy: the single smart call matched the label more often (30/39 vs 24/39), for less than half the cost. What the extra agents buy is honesty about uncertainty, and checks that don't depend on trusting the model:
- **Arguable cases.** On the five cases a fair reader could argue either way, the pipeline told the user so in 12 of 15 runs; the single agent in 6 of 15. On the Grab case (is a ride-hailing car "public transport"?) the single agent said not covered in every run, and on the one-beer case it said covered twice, with a confident reason and no question for the insurer. Most of the pipeline's strict misses are the honest kind: Vague where the label says Disputed, because the two lawyers took opposite sides and both flagged the wording.
- **Checks in code.** Neither approach made up a citation or a payout here. But only the pipeline checks every citation against the policy and computes every amount in code: with fast lawyers it caught 4 citations that failed the check and re-asked, and those scenes ended correct. The single agent's 21/21 payouts are right because the model happened to be right, not because anything checked them.
- **Its own blind spot.** The pipeline called the 6-year-old suitcase Covered (the insurer's lawyer expected an unstated wear-and-tear cut, and D19 lets the code's full payout pick the label), where the single agent correctly said Vague. This and Vague-vs-Disputed are known limits, left as they are rather than tuned on 13 hand-made cases.
- **Why smart lawyers score below fast ones (24/39 vs 25/39).** The smart lawyers flag wording as unclear more often. When both lawyers set that flag, Verifier rule 4 makes the scene Vague, so cases labelled Disputed (Grab, off-trail, beer, no-call) all came out Vague with smart lawyers, while the fast lawyers left the flag off and got Disputed on three of them. The smart pipeline still told the user the answer was arguable more often (12/15 vs 9/15), and it made no overreach on the not-covered cases, where the fast advocate turned two of them (Dad, phone) into Disputed.
- **Cost.** With smart lawyers, about 2.6x the tokens and 2.4x the price of the single call; with fast lawyers about a quarter of the price, at lower accuracy (25/39, and the fast advocate still overreaches).

The eval also found a real bug: the lawyers were never shown the policy's claim conditions, so a pre-approval rule (8.3) was invisible to them. Fixed and re-run (D35). Details and every miss: [eval/agents_results.md](eval/agents_results.md).

Labels: **REAL** = real users or real policies · **SEEDED** = fictional data I created · **REPLAY** = a recorded real run played back · **INJECTED** = a fault forced on purpose for the demo.

### How I would validate real-world impact

The evaluation above checks that the answers are right. It does not yet show that people understand their policy better. With more time:
- **Comprehension test:** 20+ travellers answer the same questions about their own policy, half after reading the PDF and half after watching the trailer. Measure correct answers and time taken.
- **Action before the trip:** follow up after the trip to see whether users asked the insurer the drafted questions, or bought cover they found they were missing.
- **More real policies:** extend the hand-labelled cases to every major Singapore travel insurer, labelled by someone with claims experience.
- **Real claim outcomes:** with consent, compare the trailer's predicted outcome with the insurer's actual claim decision.

## Not built (and why)

- **Model-generated images or video.** Slow, costly and inconsistent; a fixed SVG scene kit is used instead, and the Director only picks kit items by id.
- **Formula-based payouts** (e.g. phone depreciation by age in months). The clause is shown and the amount marked as not stated.
- **Per-item limits that differ by item type** (e.g. FWD laptop vs phone vs jewellery). The overall cap and the limits are shown as text, never a confidently wrong number.
- **Comparison mode (two policies side by side).** Deferred to protect the core; run one trip on two policies instead.
- **User testing with real people.** Time; validated on real policies and labelled cases instead.
- **Policies in other currencies.** Amounts are stored as SGD.
- **CI.** Tests, lint and typecheck run locally (`npm run test`, `npm run lint`), not on every push.

Full list with reasons: [docs/decisions.md](docs/decisions.md#not-built-and-why).

## Key trade-offs

1. **Smart lawyers for the live demo, fast lawyers by default.** Alternative: fast everywhere (cheaper, higher free-tier quota). Measured on three not-covered trap cases, fast lawyers overreached 4/18 times and smart 0/18, for about 9x the cost (US$0.256 vs US$0.029 for 9 debates). An overreaching lawyer is caught by the second lawyer and shown as Disputed rather than hidden, so fast is safe but noisier; smart is used when the answer must be right first time.
2. **Verifier as code, not an AI judge.** Alternative: a third model that reviews the lawyers and states the payout. The Verifier is plain Python: it checks that every cited clause exists and every quote matches the policy word for word, decides the outcome from fixed rules, and computes every amount from the clause data. When the policy's rule can't be computed safely (type-specific limits, two different numbers, formulas) it shows the clause instead of a number. Why: a judge model can make the same mistakes as the lawyers it judges; code can't invent a clause or a sum, and it is fully tested. Cost: it only proves a quote exists, not that the argument built on it is sound (the second lawyer and the Disputed scene cover that), and some scenes show "Limit depends on item type, see clause" where a model would have given a confident but possibly wrong figure.

## You and AI

Every time I rejected or corrected AI output is logged, with the commit, in [AI_LOG.md](AI_LOG.md).

The clearest examples are where I checked the AI against the source documents:
- [Entry 3](AI_LOG.md): the AI-drafted DemoSure policy had a dispute trap that could never trigger, and accidental ambiguities that changed the planned outcomes.
- [Entry 4](AI_LOG.md): the Reader agent turned FWD's index of defined words into fake definitions and cut the sentence that decides skiing scenarios. My hand-checked FWD checklist caught it.
- [Entry 5](AI_LOG.md): AI-written Verifier tests encoded the AI's own assumptions (a truncated clause, an invented age rule), not the policies.

### Bugs the AI caught in its own code

These were written by Claude Code and found by Claude Code while testing, not by me, so they are not in the AI log:
- The frontend fallback route served any file on the server, so `/..%2F.env` could return the API key. Found while debugging screenshots; fixed by refusing paths outside the build folder, with a regression test.
- Reopening an older recorded run crashed the player, because the result file was sent as saved and lacked fields added later. Fixed by loading it through the `RunResult` schema, with a regression test.
- When Gemini stayed busy during upload, the final error still said "The AI service is busy. Retrying…" although nothing was retrying. Found while checking old recordings; the upload now ends with the same overloaded message as a run, with regression tests for both.
- While recording the sample, the Director broke a length limit twice (one speech bubble over 50 characters), and the code threw its whole answer away, so every scene lost its art and wording and showed each claim step twice, cut off mid-word. Now over-long text is shortened at a word boundary, only the broken fields fall back, and repeated steps are dropped (D36), with tests.

### Tools and libraries

**AI tools**
- Claude Code (building)
- Claude chat (planning and second-opinion reviews)
- Gemini API (free tier for development, paid tier for the evals and the sample): Gemini 3.8 Flash and Gemini 3.5 Flash-Lite (the app's agents)

**Open-source projects**
- FastAPI
- Pydantic
- PyMuPDF
- Google Gen AI SDK (google-genai)
- python-dotenv
- python-multipart
- RapidFuzz
- Uvicorn
- pytest
- React
- TypeScript
- Vite
- Tailwind CSS
- Motion (formerly Framer Motion)
- ESLint
- concurrently
- Fontsource (Inter, Bebas Neue)
- Vitest
- Testing Library (React)
- jsdom

## Run it

**Docker (one command):**
```bash
cp .env.example .env   # optional: add GEMINI_API_KEY for live runs
docker compose up --build
```
Open http://localhost:8000. Without a key the app still starts and **Watch a sample trip** works offline.

**Local development** (Python 3.13, Node 22):
```bash
python -m venv backend/.venv && source backend/.venv/Scripts/activate   # bin/activate on macOS/Linux
npm run setup
npm run dev        # backend on :8000, frontend on :5173
npm run test       # pytest + Vitest
npm run lint       # typecheck + ESLint
```

## Disclaimer

TripTrailer explains insurance documents. It is not financial or legal advice. Always confirm coverage with your insurer.

Only public policy documents and the fictional DemoSure policy are used. The free Gemini tier may use prompts to improve Google's products, so don't upload a personal policy. The paid tier does not use prompts to improve Google's products.
