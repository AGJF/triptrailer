# Decisions

Key decisions made while building TripTrailer: the options considered, what was chosen, and what it costs.

## D1. LLM tier: free tier first, paid only for the evaluation if needed

- **Date:** 2026-12-09
- **Options considered:**
  - A. Gemini free tier only: $0, but low rate limits and a daily request cap; prompts may be used by Google to improve its products.
  - B. Paid tier only: high limits and no data reuse, but real cost and a card on file.
  - C. Free tier for development and demos; switch to paid only for the evaluation run if it hits the daily cap.
- **Chosen:** C.
- **Why:** day-to-day building fits inside free limits, and "runs at $0" keeps the project easy for others to try. The evaluation makes many calls and is the only step likely to hit the cap.
- **Cost:** the code needs a concurrency limit and retry with backoff on rate-limit errors. Only public policies and the fictional DemoSure policy may be uploaded on the free tier. If the evaluation uses the paid tier, the README must say so.

# Not built (and why)

_None yet._

# Time log (optional)

| Date | Feature | Time with Claude Code |
|---|---|---|
