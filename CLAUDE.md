# TripTrailer: instructions for Claude Code

## Product
Travel insurance policy PDF + one-sentence trip description → multi-agent analysis → a 2D animated "trailer" of the user's trip.
Each scene shows a verdict, the money (estimated cost, insurer pays, you pay), the cited clause and the steps to keep a claim valid.
Clauses the agents disagree on are shown as an animated "Disputed" scene, with a question to ask the insurer.
Principle for the whole product: fewer words, more showing.

## Architecture
- `backend/`: Python 3.13, FastAPI. `frontend/`: React + TypeScript (Vite), Tailwind CSS, Framer Motion.
- Pipeline: [Reader ∥ Trip parser] → Scriptwriter → for each scenario in parallel [Advocate ∥ Insurer's lawyer] → Verifier (pure code) → Director.
- Progress is streamed to the frontend over Server-Sent Events (SSE).
- Every run is recorded to `runs/<run_id>/` (events, result, trace) so it can be replayed without an API key.
- Agent input/output contracts are Pydantic models in `backend/app/schemas.py`. Never change them without updating the tests.
- One Docker image: the React build is served by FastAPI on port 8000.

## LLM
- All LLM calls go through `backend/app/llm.py` (validation, retries, tracing, record/replay). Never call a provider SDK anywhere else.
- Provider chosen by `LLM_PROVIDER` (default `gemini`, free tier). Models from `MODEL_SMART` (Reader, lawyers) and `MODEL_FAST` (Scriptwriter, Director, trip parser).
- Free-tier limits: cap parallel calls with `MAX_CONCURRENT_CALLS`, retry rate-limit errors (429) with exponential backoff.
- Agent outputs are JSON validated against the Pydantic schema; on invalid JSON, re-ask once with the validation error.
- Prompts live in `backend/app/prompts/*.md`, one file per agent, never as inline strings.

## Rules
- Money is computed in code (`verifier.py`), never trusted from the LLM.
- Agents may only cite clause ids and quotes from the clause map they were given.
- Send each agent only the clauses it needs (the scenario's clauses plus definitions and general exclusions), not the whole policy.
- One failing scenario must not stop the run; mark that scene `incomplete` and continue.
- Write or update tests for the verifier, PDF checks and replay with every change to them.
- Ask before adding a new dependency.
- Do not run `git commit` or `git push`. Suggest the commit message; the user commits.
- Commit messages use Conventional Commits (`feat:`, `fix:`, `test:`, `docs:`, `refactor:`, `chore:`), one concern per commit.
- Code comments explain the code only. No comments about the plan, the AI or the conversation. No long dashes.

## Terms (do not mix them up)
- Coverage verdict: `covered | partial | not_covered | unclear`. `partial` means the policy pays part of the cost.
- Scene status: `agreed | disputed | unverified | incomplete`. `incomplete` means the scene failed (timeout, rate limit); never show it as a coverage verdict.

## Verifier rules (pure Python, fully tested)
1. Every cited clause id must exist in the clause map, else the verdict is `invalid`.
2. Every quote must match its clause text with `rapidfuzz.fuzz.partial_ratio >= 90`, else `invalid`.
3. An `invalid` verdict is re-asked once with the verifier notes; if still invalid, the scene is `unverified`.
4. Both verdicts valid with the same outcome → `agreed`; different outcomes → `disputed` (verdict `unclear`).
5. Payout = min(estimated cost, clause limit) minus excess, computed from clause data. If the LLM's payout differs by more than 5%, add a verifier note.

## Scenes (2D animated trailer)
- Style: animated 2D flat vector illustration. Simple characters, simple location backgrounds, callout labels pointing at the key detail. Use only the colours in the design spec.
- Icons, poses and animation carry the meaning; text stays short.
- Scenes are built from a fixed scene kit in `frontend/src/scenes/kit/` (SVG React components): backgrounds, characters with poses, props and callouts.
- The "checker" character is only the visual form of the Verifier. It is not an agent and makes no LLM calls.
- The Director only picks kit items by id and fills short text. Never generate images or SVG with the LLM at runtime.
- Unknown background, pose or prop ids fall back to a generic one; the player must never crash.
- Text limits are enforced in the schema: caption ≤ 60 chars, speech bubble ≤ 50 chars, do-now step ≤ 60 chars.
- Trip scene beats: background → character enters → event → verdict callout → money bar → clause chip → do-now callout.
- Disputed scene beats: clause page with the ambiguous phrase highlighted → Advocate bubble (scale tips left) → Insurer bubble (scale tips right) → checker verifies both quotes, scale settles level, "Unclear" → traveller sends the insurer question.
- Invalid citation is animated too: the checker's magnifier scans the policy, red ✗ "Not in your policy", the agent retries, green ✓.
- Every scene has a "Read more" drawer with the full clause text (and page number) and, for disputes, the full arguments.
- Player controls: next/back, scene dots, autoplay (pauses on disputed scenes), arrow keys.

## Scene kit scope (build in this order)
1. Minimal kit first: 2 backgrounds (generic travel/city, generic indoor), traveller with 3 poses (standing, hurt/worried, happy), simple advocate and insurer figures, checker, scale and magnifier props, all callouts.
2. Only when the full app works end to end: add more backgrounds (airport, plane, hospital, ski slope, beach, hotel), poses, a companion and props.
3. Never start step 2 work while any core feature is unfinished.

## Run labels (three separate fields, each its own badge)
- `mode: live | replay`: how the run happened (replay = recorded real run).
- `source: real | seeded`: the policy data (seeded = fictional DemoSure policy).
- `injected: true | false`: a demo fault was switched on.
- `FORCE_FAULT=bad_citation` makes the Advocate's first answer cite a non-existent clause and sets `injected: true`. Off by default.
- With no API key the app still starts and the sample replay works.
- Comparison mode: two PDFs, scenarios generated once, lawyers + verifier run per policy, split-screen scenes, winner per scenario in the credits.

## Error states (each must be designed, not a raw error)
- Not a PDF / over 15 MB / scanned PDF with no text / not a travel policy → friendly message + upload again.
- No API key → banner offering the sample replay.
- Timeout or rate limit → "Retrying…", then only that scene is marked `incomplete`.
- SSE connection lost → "Reconnecting…", resume from the last event.

## Privacy and data
- Uploaded PDFs are never saved. Run recordings in `runs/` stay local (gitignored); only `runs/sample/` is committed, and it uses the DemoSure policy.
- Never write PDF contents or trip text to application logs.
- Never commit `.env`, API keys or real insurer PDFs (`data/policies/*.pdf`).
- Show "Explains your policy. Not financial or legal advice." on the landing page and in the credits.

## Evaluation
- `eval/ground_truth.yaml` is labelled by the human. Never create, edit or "fix" it.
- If an eval result is bad, report it. Do not change labels, expected values or the scoring to make it pass.

## Design spec
- Feel: calm, trustworthy, friendly; a travel app, not a legal tool.
- Font: Inter. Sizes 14 / 16 / 20 / 28 / 40 only; body 16, minimum 14.
- Spacing: 4, 8, 12, 16, 24, 32, 48 px only.
- Colours: background #FAFAF7, text #1F2328, muted #6B7280, primary #2563EB.
- Verdict colours: covered #16A34A, partial #7C3AED, unclear/disputed #D97706, not covered #DC2626. Always pair the colour with an icon and a word.
- Scene status `incomplete` uses muted grey (#6B7280) with a "Couldn't finish" label.
- Cards: radius 16, one soft shadow, white background.
- Motion: scenes enter with a 300ms fade + slide; the money bar animates over 600ms; respect `prefers-reduced-motion`.
- Every estimated number shows "est."; every verdict shows its clause chip.
- Every page has designed empty, loading and error states.
- Accessible: keyboard navigation, visible focus rings, AA contrast.
- Use no colours, font sizes or spacing outside this spec.

## How to work
- For any new feature, propose a short plan (files, steps, tests) and wait for approval before coding. Small fixes may be done directly.
- Work in small steps. Run `npm run test` after backend changes and `npm run lint` after frontend changes.
- If the spec is unclear or two rules conflict, stop and ask instead of guessing.

## Commands (npm scripts in the root `package.json`, no Makefile; activate `backend/.venv` first)
- `npm run dev`: run backend and frontend locally
- `npm run test`: run backend tests
- `npm run lint`: frontend typecheck and lint
- `npm run eval`: single-agent vs multi-agent evaluation
- `docker compose up`: run everything at http://localhost:8000