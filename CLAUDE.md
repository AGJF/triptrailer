# TripTrailer: instructions for Claude Code

## Product
Travel insurance policy PDF + one-sentence trip description → multi-agent analysis → a 2D animated "trailer" of the user's trip.
Each scene shows a verdict, the money (estimated cost, insurer pays, you pay), the cited clause and the steps to keep a claim valid.
Clauses the agents disagree on are shown as an animated "Disputed" scene, with a question to ask the insurer.
Principle for the whole product: fewer words, more showing.
Trust principle: never hide where an answer came from or how sure it is. Show the estimate, limit and excess behind every amount, link every outcome to its clause and page, show disagreement and uncertainty instead of guessing, show failures instead of a possibly wrong answer, and keep the run labels visible.

## Architecture
- `backend/`: Python 3.13, FastAPI. `frontend/`: React + TypeScript (Vite), Tailwind CSS, Framer Motion.
- On upload, a Plan detector (MODEL_FAST, first pages only) lists the plan names in the benefit tables; the user picks one while writing the trip. "Not sure" uses the lowest plan with `plan_assumed: true`.
- Pipeline: [Reader (text pass, then numbers pass for the chosen plan) ∥ Trip parser] → Scriptwriter → for each scenario in parallel [Advocate ∥ Insurer's lawyer] → Verifier (pure code) → Director.
- Progress is streamed to the frontend over Server-Sent Events (SSE).
- Every run is recorded to `runs/<run_id>/` (events, result, trace) so it can be replayed without an API key.
- Agent input/output contracts are Pydantic models in `backend/app/schemas.py`. Never change them without updating the tests.
- One Docker image: the React build is served by FastAPI on port 8000.

## LLM
- All LLM calls go through `backend/app/llm.py` (validation, retries, tracing, record/replay). Never call a provider SDK anywhere else.
- Provider chosen by `LLM_PROVIDER` (default `gemini`, free tier). Two models: `MODEL_SMART` (about 20 requests a day) and `MODEL_FAST` (about 500 a day).
- Model per role: Reader text pass uses `MODEL_READER` (default fast), Reader numbers pass uses `MODEL_READER_NUMBERS` (default smart); lawyers use `MODEL_LAWYERS` (default fast, smart only for the live demo); Plan detector, Trip parser, Scriptwriter and Director always use fast.
- The Reader has two passes (D15), one prompt per job:
  - Text pass (`reader.md`, fast): the policy is split into about 10-page chunks at section headings with one page of overlap, read in parallel, merged and de-duplicated in code. It copies words only, never numbers.
  - Grounding: every clause's text must appear in the policy. Failing clauses get one targeted re-ask (only those ids); anything still not found is dropped and listed in `dropped_clause_ids`. A failed re-ask never crashes the Reader.
  - Numbers pass (`reader_numbers.md`, smart, one call): the summary-table pages plus any page naming two or more plans (tables inside clauses) fill in amounts, caps, excesses (spread to the whole section) and `not_covered_on_plan`.
  - Cache in `cache/`: the text pass is keyed by PDF hash + model + prompt hash + chunking version (shared by all plans); the numbers pass adds plan + model + its prompt hash.
- The Director writes all scenes in one call, not one call per scene.
- Free-tier limits: a per-model rate limiter (`RPM_SMART`, `RPM_FAST`) queues calls above the per-minute limit; `MAX_CONCURRENT_CALLS` caps parallel calls; retry 429, 5xx and timeouts with exponential backoff and jitter (max 3); fail fast on 401/403. If the smart model is still overloaded after its retries, the call switches once to fast and the role is recorded in `fallbacks` (D22); backup-read numbers are labelled and not cached. If fast is also down, show the overload message and offer the sample.
- Daily quotas reset at 4 pm Singapore time. On demo day, run nothing before the live run; REPLAY is the backup.
- Trace every call: role, model, input/output tokens (thinking tokens count as output), latency, attempt, outcome. A run's trace includes the Plan detector call from its upload; roles served from the cache are listed in `RunResult.cached`; `trace_by_role` names the model each role used. Tokens and seconds are the main numbers; cost is shown next to them as "est. cost at paid-tier prices" from the `PRICE_*` settings.
- Tests use `FakeLLM` (scripted responses) instead of the real provider. `FORCE_FAULT` reuses the same mechanism. Real Gemini is only used for live runs and `npm run eval`.
- Agent outputs are JSON validated against the Pydantic schema; on invalid JSON, re-ask once with the validation error.
- Prompts live in `backend/app/prompts/*.md`, one file per agent, never as inline strings.

## Rules
- Money is computed in code (`verifier.py`), never trusted from the LLM.
- Agents may only cite clause ids and quotes from the clause map they were given.
- Clause ids are the policy's own numbers ("4.2", "Section 16"). If a policy has no numbers, the Reader makes a stable slug from the heading ("travel-delay"), unique within the policy.
- Optional add-ons: if the Trip parser finds an add-on in the trip text (`add_ons`), lawyers treat it as bought; otherwise an outcome that depends on an add-on is `depends`.
- Text: `clause.text` keeps the policy wording for display (NFKC only, in `pdf.py`). Quote matching uses `app.text.normalise_for_match` on both sides (quotes, dashes, hyphens, whitespace, case).
- Send each agent only the clauses it needs (the scenario's clauses plus definitions, general exclusions and claim conditions, D35), not the whole policy.
- One failing scenario must not stop the run; mark that scene `incomplete` and continue.
- The Scriptwriter lists scenarios most likely first. More than 6 is not an error: code keeps the first 6 with no extra call. Fewer than 4 fails validation and is re-asked.
- Write or update tests for the verifier, PDF checks and replay with every change to them.
- Ask before adding a new dependency.
- Do not run `git commit` or `git push`. Suggest the commit message; the user commits.
- Commit messages use Conventional Commits (`feat:`, `fix:`, `test:`, `docs:`, `refactor:`, `chore:`), one concern per commit.
- Code comments explain the code only. No comments about the plan, the AI or the conversation. No long dashes.

## Terms (do not mix them up)
- Lawyer outcome: `covered | partial | not_covered`. Lawyers always pick a side, and may add `depends_on` (a trip detail decides it) and `wording_unclear` (the clause itself is vague).
- Citation check: `valid | invalid`. Applies to one lawyer's answer before the retry; `invalid` is never a scene outcome.
- Scene outcome (what the user sees), decided only by the Verifier:
  - `covered`: the policy pays everything except your excess.
  - `partial`: the policy pays some; the user pays the rest (limit, excess or time blocks).
  - `not_covered`: the policy pays nothing.
  - `depends`: the lawyers agree, but the answer hinges on a trip detail the user controls.
  - `disputed`: the lawyers disagree.
  - `vague`: both lawyers say the wording itself is unclear, or a cited clause has a `conflict_note` (the policy states two different numbers).
  - `unverified`: an agent cited a fake or wrong clause twice, or the payout contradicts the lawyers; the result is hidden.
  - `incomplete`: timeout or rate limit; the other scenes still play.

## Verifier rules (pure Python, fully tested)
1. Every cited clause id must exist in the clause map, else the verdict is `invalid`.
2. Every quote must match its clause text with `rapidfuzz.fuzz.partial_ratio >= 90`, else `invalid`.
3. An `invalid` answer is re-asked once with the verifier notes; if still invalid, the scene is `unverified`.
4. Payout, computed from clause data. The excess comes off first, then the caps apply to what the insurer pays (D18):
   - Field meaning: `amount_sgd` is a per-unit amount (per article, per time block); `max_sgd` is the overall cap, and holds the cap when a benefit has a single cap.
   - Simple limit: min(estimated cost − excess, `amount_sgd` if set (one unit), the cap).
   - The cap is `max_sgd`, unless the clause has `age_limits`: then it is picked by the scenario's `traveller_age` (under 21 → `child`, 70 or over → `adult_70_plus`, otherwise `adult_under_70`). If `traveller_age` is null, use the lowest age cap and show "Assumed the lowest age limit" (never overstate a payout). Ages 21 to 25 use the adult cap with the note "may count as a child if studying full-time".
   - Time-based (clause has `per_hours` and the scenario has `duration_hours`: a delay, hospital stay or quarantine): full blocks = floor(`duration_hours` / `per_hours`); payout = min(blocks × `amount_sgd` − excess, the cap). These are fixed cash allowances, so the cost estimate never caps them; it only decides the shortfall wording, and the note "Fixed allowance: $X per full N hours, paid regardless of cost." is added (D24).
   - The numbers come from the benefit clause both lawyers cite (first one), otherwise the advocate's first cited benefit. If both say covered or partial but neither cites a benefit clause → `unverified`.
   - Disputed and vague scenes show no payout. Each lawyer's own estimate appears only in the debate view, labelled as theirs.
   - Time-based but either number is missing: no payout is computed; show the clause rate with the note "Depends on delay length".
   - If the LLM's payout differs from the computed one by more than 5%, add a verifier note.
   - When a limit lowers the payout, add a note naming it: "Pays up to the policy limit of $X.", "Pays up to $X for any one item." or "Capped at the policy limit of $X." Notes are written for the user; the frontend shows them as written and never matches on their wording.
   - Every `unverified` scene records why in `unverified_reason`: `citation` (still invalid after the re-ask), `zero_payout` (covered but the numbers give $0) or `no_benefit` (covered but no benefit clause cited). Only `citation` plays the magnifier beat, ending on ✗.
   - `citation_fixes` lists every citation problem the Verifier caught and sent back (`role`, `clause_id`, `problem`: `no_such_clause` or `quote_not_found`), so the trailer can play the ✗ → retry → ✓ beat and name the rejected clause ("✗ Clause 9.9 — not in your policy").
5. Scene outcome, first matching rule wins:
   1. Timeout or rate limit → `incomplete`.
   2. A citation still invalid after the retry → `unverified`.
   3. The benefit clause the lawyers rely on has `not_covered_on_plan: true` → `not_covered`, citing that clause, with the note "Not covered on your <plan> plan". No payout maths runs. This is a fact from the policy table, so it beats a dispute, a vague flag or `depends_on` (D23).
   4. `vague`, in either of two cases:
      - both lawyers set `wording_unclear` → label "≈ Vague policy";
      - a clause the lawyers cite has a `conflict_note` (the policy states two different numbers) → label "≈ Policy gives two different limits", show both numbers, and the insurer question names both, e.g. "Your summary table says S$600 per article on the Plus plan, but Section 19 says S$700. Which limit applies to my claim?" No payout maths runs.
   5. Lawyers disagree on whether the policy pays (covered or partial vs not_covered) → `disputed` (D19). Covered vs partial is agreement: the code's payout picks the label; if no payout can be computed, the label is `partial`.
   6. They agree and either gives `depends_on` → `depends`. The scene shows no money itself; the Verifier runs rule 9's payout logic as if the answer is yes and stores `if_yes: {outcome, payout_sgd, you_pay_sgd}` (D31). With no computable payout, `if_yes.outcome` is the cautious lawyer label and `payout_sgd` is null. The player shows "If yes → ◐ Partly covered, insurer pays $700" and "If not → it may not be covered; check the clause".
   7. A clause the lawyers cite has a `limits_note` (per-item limits differ by item type) → keep the lawyers' agreed label but compute no payout: the scene shows the overall cap plus the note, and the money bar says "Limit depends on item type, see clause". A confidently wrong number is worse than no number.
   8. They agree on `not_covered` → `not_covered`.
   9. They agree on `covered` or `partial`, and the code payout decides the label:
      - payout is 0 → contradiction: add a verifier note and use `unverified`
      - otherwise shortfall = estimated cost − payout:
        - shortfall is 0 → `covered`
        - shortfall ≤ excess (only the excess is missing) → `covered`, and the money bar says "You pay $X excess"
        - shortfall > excess → `partial`
      - Test cases: $1,500 cost, $1,400 payout, $100 excess → `covered`; $1,200 phone, $500 item limit → `partial`; $2,500 bill, $2,000 limit, $100 excess, $2,000 payout → `partial` (excess first, D18); 9h delay, $150 cost, $100 payout → `partial`
      - payout can't be computed (no amount in the clause) → keep the lawyers' label and add the note "Amount not stated in policy"

Required Verifier test cases (write these first, from the policy, not from the implementation):
- Every rule in the outcome order above, including which rule wins when two apply.
- Excess only: shortfall equal to the excess → `covered` with "You pay $X excess".
- Time blocks: DemoSure 9 hours at $100 per 6 hours → $100; FWD Business 9 hours at $50 per 3 hours (max $800) → $150.
- `not_covered_on_plan` → `not_covered` with the plan note, no payout maths, even when the lawyers disagree (advocate covered, insurer not_covered) or one adds `depends_on`.
- Time-based allowance above the cost estimate: DemoSure 13 hours, $120 cost → 2 blocks, payout $200 (`covered`).
- FWD medical, Business plan: `traveller_age` 72, $150,000 bill, `age_limits` adult_70_plus $100,000 → payout $100,000 (partial); the same bill at age 40 → $150,000 (covered).
- FWD phone theft ($1,400 phone, baggage cap $5,000, `limits_note` set) → no computed payout; the money bar says "Limit depends on item type, see clause".
- Lawyers agree on covered but the computed payout is 0 → `unverified` with a note.
- Singlife S19 baggage, Plus plan: `conflict_note` (table S$600 vs clause S$700) → `vague` with the "two different limits" label and both numbers in the insurer question.
- DemoSure traps from `eval/ground_truth.yaml`: ankle $1,500 → covered, pays $1,400 ("You pay $100 excess"); 9-hour delay → partial $100; $1,200 phone → partial $500; $2,500 bill with $2,000 limit and $100 excess → partial $2,000, you pay $500 (excess first, D18).

## Scenes (2D animated trailer)
- Style: animated 2D flat vector illustration. Simple characters, simple location backgrounds, callout labels pointing at the key detail. Use only the colours in the design spec.
- Icons, poses and animation carry the meaning; text stays short.
- Scenes are built from a fixed scene kit in `frontend/src/scenes/kit/` (SVG React components): backgrounds, characters with poses, props and callouts.
- The "checker" character is only the visual form of the Verifier. It is not an agent and makes no LLM calls.
- The Director only picks kit items by id and writes the caption, claim steps and debate text. The setting line ("Day 3 · Niseko") is built in code from the scenario day and trip destination. Never generate images or SVG with the LLM at runtime.
- Unknown background, pose or prop ids fall back to a generic one; the player must never crash.
- Text limits are enforced in the schema: caption ≤ 60 chars, speech bubble ≤ 50 chars, do-now step ≤ 60 chars. If the Director's answer still breaks a limit after the re-ask, code shortens the text at a word boundary and keeps every valid field; only broken fields fall back (D36).
- Trip scene beats: background → character enters → event → verdict callout → money bar → clause chip → do-now callout.
- Disputed scene beats: clause page with the ambiguous phrase highlighted → Advocate bubble (scale tips left) → Insurer bubble (scale tips right) → checker verifies both quotes, scale settles level, "Disputed" → traveller sends the insurer question. If either lawyer gave `depends_on`, show it in the dispute card ("It may depend on: …").
- Vague policy scene beats: clause page with the vague phrase highlighted → both lawyers shrug → "Vague policy" → traveller sends the insurer question.
- Invalid citation is animated too: the checker's magnifier scans the policy, red ✗ naming the clause ("✗ Clause 9.9 — not in your policy"), the agent retries, green ✓. If the retry also fails, the scene ends on ✗ and the Verifier's note explains it in plain words.
- Disputed scenes show each lawyer's own deciding quote (their first non-definition citation): the clause name in their bubble, and the quote highlighted in a card on their side. Vague scenes show the shared clause as a policy page with the quote highlighted. Both end with the insurer question (with a copy button) and the clause chips.
- For a conflict, code checks that the insurer question names both amounts from the `conflict_note`; if it doesn't, the question is rebuilt from the note.
- Clause names hide the Reader's suffixes: "Section 19-benefit-1" shows as "Section 19".
- Every scene has a "Read more" drawer (a modal dialog: focus stays inside, Esc closes it and focus returns) with the run labels, the full clause text, both lawyers' full arguments on disputed and vague scenes (their own estimates labelled as theirs), and any rejected citation (role, clause, problem).
- Pages are always PDF pages (from the `--- page N ---` markers), never the policy's printed page numbers. The drawer labels them "PDF page 19", and the label is a link that opens the PDF at that page (`#page=19`), only when the PDF's hash matches the run's `pdf_sha256` (the uploaded file in this browser, or the committed DemoSure PDF); otherwise it is plain text, with "(PDF not stored, for privacy)" in the drawer when the run has a hash, and no note when it has none (D32).
- Scenes play in trip order by `day` (D30); the result data keeps the Scriptwriter's likelihood order.
- Clause chips: benefit clauses first, definitions last. Definitions are named by their term ('Definition: "you"'), never by the Reader's internal id. A not covered verdict shows its deciding quote in one line under the verdict, with its clause.
- Player controls: next/back, scene dots, autoplay (pauses on disputed, vague and depends scenes, which ask the user to act; D25), arrow keys.
  - The pause hint fits the outcome: "Your turn: ask the insurer the question above" (disputed, vague) or "Your turn: answer the question above" (depends).
  - Keys: ← → change scene (ignored while the drawer is open), Space toggles autoplay (ignored when a button, link or field has focus), Esc closes the drawer.
- End credits follow the last scene ("Roll credits →", or autoplay after the last scene): coverage counts per outcome, gaps (partly covered and not covered, with the Verifier's amounts only), questions for the insurer (disputed and vague only, each with the lawyers' deciding clauses, plus "Copy all questions"), the merged claim checklist, and the crew roll from the trace (model, calls, tokens, seconds per role; cached roles say "From the cache"; backup models are labelled; the Verifier is "Code, no AI"). Then "Watch again", "New trailer" and the disclaimer.

## Scene kit scope (build in this order)
1. Minimal kit first: 2 backgrounds (generic travel/city, generic indoor), traveller with 3 poses (standing, hurt/worried, happy), simple advocate and insurer figures, checker, scale and magnifier props, all callouts.
2. Only when the full app works end to end: add more backgrounds (airport, plane, hospital, ski slope, beach, hotel), poses, a companion and props.
3. Never start step 2 work while any core feature is unfinished.

## Run labels (three separate fields, each its own badge)
- `mode: live | replay`: how the run happened (replay = recorded real run).
- `source: real | seeded`: the policy data (seeded = fictional DemoSure policy).
- `injected: true | false`: a demo fault was switched on.
- `FORCE_FAULT` injects a demo fault and sets `injected: true`. Off by default. Values:
  - `bad_citation`: the Advocate's first answer cites a non-existent clause; the retry succeeds (detected and recovered).
  - `bad_citation_twice`: the retry also fails, so the scene becomes `unverified`.
  - `timeout`: one scenario's lawyer call times out, so that scene becomes `incomplete` and the others still play.
- With no API key the app still starts and the sample replay works.
- Development only: `?run=fixtures` plays handmade test scenes with a single TEST FIXTURE badge instead of the three run labels, because they are neither a live run nor a recorded replay. Any screenshot of them must keep that badge.
- Comparison mode (two PDFs side by side): deferred, NOT BUILT. Do not build it. The same insight is shown by running one trip on two policies, one trailer after the other.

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
- Lawyer honesty (D20): compare fast vs smart lawyers on the honesty cases (DemoSure skiing on a marked trail, where an add-on is invented; Mum's daily diabetes medication, where the emergency exception is misused) and report how often each model invents an argument the policy doesn't support.
- Real policies use "reasonable" often, so vague-wording flags may be common. Report the rate; do not tune prompts just to make it disappear.
- DemoSure is frozen once `runs/sample/` is recorded; any later edit means re-recording the sample. `test_pdf.py` locks the clause 4.1 page split.

## Design spec (D21: cinematic trailer)
- Feel: a movie trailer you're about to watch. Dark theatre, film grain, letterbox bars, a big play button, voice-over taglines. The trust comes from the content: exact quotes, PDF-page links and transparent money.
- Film metaphor everywhere: the policy is "the script", the trip is "cast & location", processing is "now filming", the result is "the premiere"; the agents are the crew (script supervisor = Reader, screenwriter = Scriptwriter, two lawyers, fact-checker = Verifier, director).
- Fonts are bundled with @fontsource (Latin subset, only the weights used), never loaded from a CDN, so the app works offline (D26).
- Fonts: Inter for all body text and UI; Bebas Neue only for big trailer titles, scene captions and crew roles. Sizes 14 / 16 / 20 / 28 / 40, plus 52 / 56 / 96 for display titles only; body 16, minimum 14.
- Spacing: 4, 8, 12, 16, 24, 32, 48 px only.
- Colours (tokens in `frontend/src/index.css`, use the tokens, never raw hex): theatre #0B0D12, panel #151A23, text #F3F4F6, muted #9CA3AF, line #262C38, gold accent #F5B83D, primary #3B82F6.
- Outcome colours, lightened for AA contrast on dark, always paired with an icon and a label:
  - covered #4ADE80 ✓ "Covered" · partial #A78BFA ◐ "Partly covered" · not covered #F87171 ✗ "Not covered"
  - depends #60A5FA ? "Depends on you" · disputed #FBBF24 ⚖ "Disputed" · vague #FBBF24 ≈ "Vague policy" (or "Policy gives two different limits" for a conflict)
  - unverified #9CA3AF ! "Couldn't verify" · incomplete #9CA3AF … "Couldn't finish"
- Buttons: primary is a white "play" button with dark text; secondary is translucent glass.
- Money bar: the estimated cost always shows "est.". When an excess applies, say so plainly ("You pay $100 excess"). When the plan was assumed, add "Assumed Lite plan. Check your policy schedule." with the assumed plan's name.
- Cards: radius 16, panel colour, a thin line border.
- Motion: scenes enter with a 300ms fade + slide; the money bar animates over 600ms; trailer cuts cross-fade with a slow zoom; respect `prefers-reduced-motion` (grain and loops stop).
- Every estimated number shows "est."; every outcome shows its clause chip.
- Every page has designed empty, loading and error states.
- Accessible: keyboard navigation, visible gold focus rings, AA contrast.
- Use no colours, font sizes or spacing outside this spec.
- Stage seats and the landing backdrop are illustration, exempt from the UI tokens and type scale (D33).

## How to work
- For any new feature, propose a short plan (files, steps, tests) and wait for approval before coding. Small fixes may be done directly.
- Work in small steps. Run `npm run test` after backend changes and `npm run lint` after frontend changes.
- If the spec is unclear or two rules conflict, stop and ask instead of guessing.

## Commands (npm scripts in the root `package.json`, no Makefile; activate `backend/.venv` first)
- `npm run dev`: run backend and frontend locally
- `npm run test`: run backend (pytest) and frontend (Vitest) tests; `npm run test:api` or `npm run test:ui` runs one side
- `npm run lint`: frontend typecheck and lint
- `npm run eval`: single-agent vs multi-agent evaluation
- `docker compose up`: run everything at http://localhost:8000