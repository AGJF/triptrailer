// Test fixtures, not recorded runs: one scene per outcome and per money-bar case, built from
// DemoSure clauses so the shapes match what the backend sends. Labelled seeded wherever shown.
import type { Dispute, Outcome, RunResult, Scene, Verdict } from "../lib/types";

const verdict = (role: "advocate" | "insurer", outcome: Verdict["outcome"], payout: number | null): Verdict => ({
  role, outcome, claimed_payout_sgd: payout, reasoning: `The ${role}'s reading of the clause.`,
  citations: [{ clause_id: "2.1", quote: "We will pay the medical expenses" }],
  conditions_to_claim: [], depends_on: null, wording_unclear: false,
});

const dispute: Dispute = {
  advocate_bubble: "Daily medication isn't a flare-up.",
  insurer_bubble: "It's a pre-existing condition.",
  insurer_question: "Is an emergency caused by a condition treated daily covered under clause 2.1?",
  advocate: verdict("advocate", "covered", 2400),
  insurer: verdict("insurer", "not_covered", 0),
};

export function makeScene(outcome: Outcome, overrides: Partial<Scene> = {}): Scene {
  return {
    scenario_id: `fx-${outcome}`, outcome, label: null,
    background_id: "city", pose: "standing", props: [],
    setting: "Day 3 · Niseko", caption: `Fixture: ${outcome}`,
    money: { estimated_cost_sgd: 1500, insurer_pays_sgd: null, you_pay_sgd: null, excess_sgd: null },
    clauses: [{ id: "2.1", section: "Medical expenses overseas", page: 1, text: "We will pay the medical expenses…", quote: "We will pay the medical expenses" }],
    do_now: [], depends_on: null, notes: [], dispute: null,
    unverified_reason: null, citation_fixes: [],
    ...overrides,
  };
}

export const FIXTURES = {
  covered: makeScene("covered", {
    money: { estimated_cost_sgd: 1500, insurer_pays_sgd: 1400, you_pay_sgd: 100, excess_sgd: 100 },
    notes: ["You pay $100 excess."], do_now: ["Keep all original medical receipts"],
  }),
  coveredWithFix: makeScene("covered", {
    money: { estimated_cost_sgd: 1800, insurer_pays_sgd: 1700, you_pay_sgd: 100, excess_sgd: 100 },
    citation_fixes: [{ role: "advocate", clause_id: "9.9", problem: "no_such_clause" }],
  }),
  partial: makeScene("partial", {
    money: { estimated_cost_sgd: 2500, insurer_pays_sgd: 2000, you_pay_sgd: 500, excess_sgd: 100 },
    notes: ["Pays up to the policy limit of $2,000."],
  }),
  allowanceAboveEstimate: makeScene("covered", {
    money: { estimated_cost_sgd: 120, insurer_pays_sgd: 200, you_pay_sgd: 0, excess_sgd: null },
    notes: ["Fixed allowance: 2 × $100 (per full 6 hours), paid regardless of cost."],
  }),
  itemTypeLimit: makeScene("partial", {
    money: { estimated_cost_sgd: 1400, insurer_pays_sgd: null, you_pay_sgd: null, excess_sgd: null },
    notes: ["Limit depends on item type, see clause baggage: mobile phone S$500 total."],
  }),
  notCovered: makeScene("not_covered", {
    money: { estimated_cost_sgd: 1200, insurer_pays_sgd: 0, you_pay_sgd: 1200, excess_sgd: null },
    notes: ["Not covered on your Lite plan (clause 22)."],
  }),
  depends: makeScene("depends", { depends_on: "Were you skiing on a marked trail?", do_now: ["Stay on marked trails"] }),
  disputed: makeScene("disputed", { dispute }),
  vague: makeScene("vague", { label: "Vague policy", dispute }),
  twoLimits: makeScene("vague", {
    label: "Policy gives two different limits", dispute,
    notes: ["Clause Section 19: Summary table: S$600 per article (Plus). Clause text: S$700 for any article."],
  }),
  unverifiedCitation: makeScene("unverified", {
    unverified_reason: "citation", citation_fixes: [{ role: "advocate", clause_id: "9.9", problem: "no_such_clause" }],
    notes: ["advocate: clause 9.9 does not exist in this policy"],
  }),
  unverifiedZeroPayout: makeScene("unverified", {
    unverified_reason: "zero_payout", notes: ["The lawyers say it is paid, but the policy's numbers give $0."],
  }),
  unverifiedNoBenefit: makeScene("unverified", {
    unverified_reason: "no_benefit", notes: ["Both lawyers say it is paid, but neither cites a benefit clause."],
  }),
  incomplete: makeScene("incomplete", { notes: ["The insurer agent failed: Gemini is overloaded right now."] }),
} satisfies Record<string, Scene>;

export function makeResult(scenes: Scene[]): RunResult {
  return {
    policy_name: "DemoSure", plan: null, plan_assumed: false,
    trip: { destination: "Niseko", duration_days: 7 }, scenes,
    labels: { mode: "replay", source: "seeded", injected: false },
    fallbacks: [], cached: ["reader", "reader_numbers"],
    trace_by_role: {
      advocate: { calls: 4, input_tokens: 11504, output_tokens: 1107, latency_ms: 9695, est_cost_usd: 0.006, models: ["gemini-3.5-flash-lite"] },
      insurer: { calls: 4, input_tokens: 11492, output_tokens: 1058, latency_ms: 10971, est_cost_usd: 0.006, models: ["gemini-3.5-flash-lite"] },
    },
    trace_totals: { calls: 8, input_tokens: 22996, output_tokens: 2165, latency_ms: 20666, est_cost_usd: 0.012 },
  };
}
