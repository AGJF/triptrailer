# TripTrailer

**See what goes wrong on your trip, before it happens.**

TripTrailer turns a travel insurance policy PDF into an animated 2D movie of your own trip. Each scene shows something likely to go wrong, what the policy pays, the exact clause it comes from, and what to do at that moment to keep your claim valid. If a clause is unclear, the scene is marked **Disputed** so you know it needs extra care.

## Problem & who it's for

Singapore travellers buy travel insurance but rarely read the policy wording, because the paperwork is too much. They only find out what is not covered when a claim is rejected. TripTrailer helps them understand their insurance better, so they can make better-informed decisions.

Generic summaries don't help, because they only turn long text into shorter text, so people who don't like reading still won't read it. Turning words into animated scenes helps people who skip long documents actually understand whether their insurance has gaps or other issues.

## Demo

## How it works

| Agent | Job |
|---|---|
| Reader | Policy PDF → structured clause map |
| Scriptwriter | Trip + clauses → the most likely scenarios, with estimated costs |
| Advocate | The policyholder's best honest reading |
| Insurer's lawyer | The insurer's strictest honest reading |
| Verifier (code) | Checks citations exist and quotes match, computes payouts, labels each scene agreed / disputed / invalid |
| Director | Verified results → scene JSON for the movie |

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

### Tools and libraries

**AI tools**
- Claude Code
- Gemini API (free tier)

**Open-source projects**
- FastAPI
- Pydantic
- Uvicorn
- pytest
- React
- TypeScript
- Vite
- Tailwind CSS
- Motion (formerly Framer Motion)
- ESLint
- concurrently

## Run it

## Disclaimer

TripTrailer explains insurance documents. It is not financial or legal advice. Always confirm coverage with your insurer.

Only public policy documents and the fictional DemoSure policy are used. The free Gemini tier may use prompts to improve Google's products, so don't upload a personal policy.
