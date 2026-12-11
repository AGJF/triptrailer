# TripTrailer

**See what goes wrong on your trip, before it happens.**

TripTrailer turns a travel insurance policy PDF into an animated 2D movie of your own trip. Each scene shows something likely to go wrong, what the policy pays, the exact clause it comes from, and what to do at that moment to keep your claim valid. When the answer isn't certain, the scene says why: the agents disagree (**Disputed**), the wording itself is vague (**Vague policy**), or it depends on something you do on the trip (**Depends on you**).

## Problem & who it's for

Singapore travellers buy travel insurance but rarely read the policy wording, because the paperwork is too much. They only find out what is not covered when a claim is rejected. TripTrailer helps them understand their insurance better, so they can make better-informed decisions.

Generic summaries don't help, because they only turn long text into shorter text, so people who don't like reading still won't read it. Turning words into animated scenes helps people who skip long documents actually understand whether their insurance has gaps or other issues.

## Demo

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
| ≈ Vague policy | Both lawyers say the wording itself is unclear; the app drafts a question for your insurer |
| ! Couldn't verify | An agent cited a clause that doesn't exist, or the numbers contradicted each other, so the answer is hidden rather than risk a wrong one |
| … Couldn't finish | A timeout or rate limit; the other scenes still play |

Every amount shows the estimate, limit and excess behind it, and every outcome links to the exact clause and page.

**Assumptions:** when the two lawyers agree the policy pays but one says "covered" and the other "partial", this is treated as a question about money, and the code's payout picks the label (D19). A rare case where part of a claim is excluded (for example one item in a bag) would therefore also count as agreement, and the payout would not show that exclusion.

**Prompt-versioned cache:** the Reader reads each policy once. Its clause map is cached under a key made from the PDF's hash, the chosen plan, the model and a hash of the Reader prompt, so editing the prompt automatically invalidates old results.

**Cost estimate:** every agent call is traced with its tokens and time, and shown with an "est. cost at paid-tier prices". The prices are the Gemini API's paid-tier list prices per 1M tokens, from https://ai.google.dev/gemini-api/docs/pricing, checked on 2026-12-10: Gemini 3.8 Flash (smart) $1.50 input / $7.50 output at the standard rate (its introductory price ends 31 Dec 2026), Gemini 3.5 Flash-Lite (fast) $0.30 input / $2.50 output. Thinking tokens count as output, as Google bills them. The app itself runs on the free tier, so these are estimates, not charges (D10, D28).

## Collaboration failure

1. **Invalid citation:** an agent cites a clause that doesn't exist → the Verifier rejects it → that agent is re-asked with the Verifier's notes.
2. **Disagreement:** the Advocate and the Insurer's lawyer reach different outcomes → the scene becomes **Disputed** → the app drafts a question to ask the insurer.

## Validation

| What | How | Result | Label |
|---|---|---|---|

Labels: **REAL** = real users or real policies · **SEEDED** = fictional data I created · **REPLAY** = a recorded real run played back · **INJECTED** = a fault forced on purpose for the demo.

## Not built (and why)

## Key trade-offs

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

### Tools and libraries

**AI tools**
- Claude Code (building)
- Claude chat (planning and second-opinion reviews)
- Gemini API, free tier: Gemini 3.8 Flash and Gemini 3.5 Flash-Lite (the app's agents)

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

## Disclaimer

TripTrailer explains insurance documents. It is not financial or legal advice. Always confirm coverage with your insurer.

Only public policy documents and the fictional DemoSure policy are used. The free Gemini tier may use prompts to improve Google's products, so don't upload a personal policy.
