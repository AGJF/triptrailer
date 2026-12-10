# Demo notes

Moments worth showing or saying in the demo, collected as they happened.

## Live-run plan (demo day)
- Lawyers on the smart model for the live run (`MODEL_LAWYERS=smart`). About 8 smart calls per run, so about 2 live runs a day.
- Run nothing before the demo, so the full daily quota is available (it resets at 4 pm Singapore time).
- Keep the recorded REPLAY sample ready as the backup.

## Moments
- **Validation plus self-correction:** "The Director broke the length limits, the schema caught it, and it was re-asked with the exact errors and fixed itself." Visible in the trace as an `invalid` attempt followed by `ok`.
- **Real outage handled:** Gemini returned HTTP 503 "high demand" during a Reader run; the client backed off, retried, and the run finished.
- **The policy contradicts itself:** Singlife's summary table says S$600 per article on Plus, the clause text says S$700. The app shows "≈ Policy gives two different limits" and drafts the insurer question with both numbers.
- **Same event, three wordings:** Grab late to the airport, missed flight. DemoSure: disputed ("taxi … operating to a published timetable"). Singlife: not covered (implied, "does not include taxis"). FWD: not covered (explicit, "excludes any taxis, private hire vehicles…").
- **Age decides the cap:** FWD medical, $150,000 bill. Aged 72 → pays $100,000; aged 40 → pays $150,000.
- **Splitting the Reader:** one smart call scored 0/10 (timed out), fast-texts plus smart-numbers in chunks scored 10/10 on both real policies (`eval/reader_results.md`).
