// Handmade test scenes, not recorded runs: one scene per outcome and per money-bar case. Each one
// keeps its caption, clauses, notes and question about the same event. Most use DemoSure wording;
// the item-type limit and the two-limits case need the FWD and Singlife clauses used in the backend
// tests. Shown with a TEST FIXTURE label, never as a replay.
import type { ClauseRef, Dispute, Outcome, RunResult, Scene, Verdict } from "../lib/types";

const clause = (id: string, section: string, page: number, type: ClauseRef["type"], text: string, quote = text): ClauseRef =>
  ({ id, section, page, type, text, quote });

const C = {
  preExisting: clause("1.3", "Definitions", 1, "definition",
    "\"Pre-existing condition\" means any illness or injury for which you received medical advice, treatment or medication in the 12 months before the trip started."),
  publicTransport: clause("1.4", "Definitions", 1, "definition",
    "\"Public transport\" means any licensed bus, train, ferry, taxi or commercial flight operating to a published timetable."),
  valuables: clause("1.5", "Definitions", 1, "definition", "\"Valuables\" means jewellery, watches, cameras, mobile phones, laptops and tablets."),
  unattended: clause("1.6", "Definitions", 1, "definition",
    "\"Unattended\" means left where you cannot see it and are not able to stop it being taken."),
  medical: clause("2.1", "Medical expenses overseas", 1, "benefit",
    "We will pay the medical expenses charged by a licensed hospital or doctor overseas for an injury or illness that happens during the trip, up to $200,000."),
  medicalExcess: clause("2.2", "Medical expenses overseas", 1, "condition",
    "You must pay the first $100 of each claim under this section (the excess)."),
  delay: clause("3.1", "Travel delay", 1, "benefit",
    "If your scheduled public transport is delayed by at least 6 hours because of a strike, bad weather or mechanical breakdown, we will pay $100 for every full 6 hours of delay, up to $1,000."),
  baggage: clause("4.1", "Baggage and personal belongings", 1, "benefit",
    "We will pay for loss of, theft of or damage to your baggage and personal belongings during the trip, up to $3,000 in total and up to $500 for any one item, pair or set."),
  valuablesUnattended: clause("4.3", "Baggage and personal belongings", 2, "exclusion",
    "We will not pay for valuables left unattended, including valuables left in a locked vehicle."),
  winterSports: clause("6.1", "Winter sports", 2, "benefit", "We will cover skiing and snowboarding on marked trails within resort boundaries."),
  preExistingExclusion: clause("7.1", "General exclusions", 2, "exclusion", "We will not pay any claim arising from a pre-existing condition."),
  preApproval: clause("8.3", "Claim conditions", 2, "condition",
    "Medical treatment costing more than $2,000 must be approved in advance by our 24-hour assistance line, except in an emergency."),
  fwdBaggage: clause("baggage", "Theft of or damage to baggage or personal belongings", 16, "benefit",
    "baggage or personal belongings are stolen or accidentally damaged"),
  singlifeBaggage: clause("Section 19-benefit-1", "Loss or Damage of Baggage", 32, "benefit",
    "We will cover You for loss, theft or Accidental damage to Your personal belongings or baggage during Your Trip, up to S$1,000 for laptop and up to S$700 for any article",
    "up to S$700 for any article"),
};

const verdict = (role: "advocate" | "insurer", outcome: Verdict["outcome"], cites: ClauseRef[], extra: Partial<Verdict> = {}): Verdict => ({
  role, outcome, claimed_payout_sgd: null, reasoning: `The ${role}'s reading of the clause.`,
  citations: cites.map((c) => ({ clause_id: c.id, quote: c.quote })),
  conditions_to_claim: [], depends_on: null, wording_unclear: false, ...extra,
});

const medicationDispute: Dispute = {
  advocate_bubble: "The emergency happened on the trip.",
  insurer_bubble: "Daily insulin makes it pre-existing.",
  insurer_question: "My mother takes daily insulin for diabetes. If she has a sudden emergency abroad, is it excluded as a pre-existing condition under clause 7.1?",
  advocate: verdict("advocate", "covered", [clause("2.1", "Medical expenses overseas", 1, "benefit", C.medical.text, "for an injury or illness that happens during the trip")],
    { reasoning: "The flare-up was a sudden emergency during the trip, and clause 2.1 pays for an illness that happens during the trip." }),
  insurer: verdict("insurer", "not_covered", [C.preExistingExclusion,
    clause("1.3", "Definitions", 1, "definition", C.preExisting.text, "received medical advice, treatment or medication in the 12 months before the trip started")],
    { reasoning: "She takes insulin every day, so her diabetes is a pre-existing condition under the definition, and clause 7.1 excludes any claim arising from it." }),
};

const trailDispute: Dispute = {
  advocate_bubble: "You were inside the resort.",
  insurer_bubble: "Between runs isn't a marked trail.",
  insurer_question: "Does snowboarding inside the resort, but between two marked runs, count as \"on marked trails\" under clause 6.1?",
  advocate: verdict("advocate", "covered", [C.winterSports], {
    wording_unclear: true, reasoning: "You stayed inside the resort's patrolled area, which a fair reading of \"on marked trails\" includes.",
  }),
  insurer: verdict("insurer", "not_covered", [C.winterSports], {
    wording_unclear: true, reasoning: "The ground between two runs is not itself a marked trail, so clause 6.1 does not cover the fall.",
  }),
};

const twoLimitsDispute: Dispute = {
  advocate_bubble: "The clause says S$700.",
  insurer_bubble: "The table says S$600.",
  insurer_question: "Your summary table says S$600 per article on the Plus plan, but Section 19 says S$700. Which limit applies to my claim?",
  advocate: verdict("advocate", "partial", [C.singlifeBaggage], {
    claimed_payout_sgd: 700, reasoning: "Section 19's clause text says S$700 for any article, so the camera is paid up to S$700.",
  }),
  insurer: verdict("insurer", "partial", [C.singlifeBaggage], {
    claimed_payout_sgd: 600, reasoning: "The summary table limits any one article to S$600 on the Plus plan.",
  }),
};

export function makeScene(outcome: Outcome, overrides: Partial<Scene> = {}): Scene {
  return {
    scenario_id: `fx-${outcome}`, outcome, label: null,
    background_id: "city", pose: "standing", props: [],
    setting: "Day 3 · Niseko", caption: "You fracture your wrist while skiing",
    money: { estimated_cost_sgd: 1500, insurer_pays_sgd: null, you_pay_sgd: null, excess_sgd: null },
    clauses: [C.medical], do_now: [], depends_on: null, notes: [], dispute: null,
    unverified_reason: null, citation_fixes: [],
    ...overrides,
  };
}

const fakeCitation = [{ role: "advocate" as const, clause_id: "9.9", problem: "no_such_clause" as const }];

export const FIXTURES = {
  covered: makeScene("covered", {
    pose: "hurt", props: ["snowboard", "receipt"], clauses: [C.medical, C.medicalExcess, C.winterSports],
    money: { estimated_cost_sgd: 1500, insurer_pays_sgd: 1400, you_pay_sgd: 100, excess_sgd: 100 },
    notes: ["You pay $100 excess."], do_now: ["Keep all original medical receipts"],
  }),
  coveredWithFix: makeScene("covered", {
    pose: "hurt", props: ["snowboard", "receipt"], clauses: [C.medical, C.medicalExcess, C.winterSports],
    money: { estimated_cost_sgd: 1800, insurer_pays_sgd: 1700, you_pay_sgd: 100, excess_sgd: 100 },
    notes: ["You pay $100 excess."], citation_fixes: fakeCitation,
  }),
  partial: makeScene("partial", {
    setting: "Day 4 · Niseko", caption: "Your phone is snatched from your hand", pose: "hurt", props: ["phone"],
    clauses: [C.baggage, C.valuables],
    money: { estimated_cost_sgd: 1200, insurer_pays_sgd: 500, you_pay_sgd: 700, excess_sgd: null },
    notes: ["Pays up to $500 for any one item."], do_now: ["Report the theft to police within 24 hours"],
  }),
  allowanceAboveEstimate: makeScene("covered", {
    setting: "Day 1 · Niseko", caption: "A snowstorm delays your flight by 13 hours", background_id: "airport",
    pose: "worried", props: ["plane", "suitcase"], clauses: [C.delay, C.publicTransport],
    money: { estimated_cost_sgd: 120, insurer_pays_sgd: 200, you_pay_sgd: 0, excess_sgd: null },
    notes: ["Fixed allowance: 2 × $100 (per full 6 hours), paid regardless of cost."],
    do_now: ["Get written confirmation of the delay from the airline"],
  }),
  itemTypeLimit: makeScene("partial", {
    setting: "Day 4 · Niseko", caption: "Your phone is stolen from your bag", pose: "hurt", props: ["phone"],
    clauses: [C.fwdBaggage],
    money: { estimated_cost_sgd: 1400, insurer_pays_sgd: null, you_pay_sgd: null, excess_sgd: null },
    notes: ["Limit depends on item type, see Clause baggage: Per-item limits vary by item type: laptop / tablet S$1,000 total, mobile phone S$500 total, jewellery S$500 total, all other items S$500 each."],
  }),
  notCovered: makeScene("not_covered", {
    setting: "Day 5 · Niseko", caption: "Your phone is stolen from a ski lodge table", background_id: "indoor",
    pose: "hurt", props: ["phone"], clauses: [C.valuables, C.valuablesUnattended, C.unattended],
    money: { estimated_cost_sgd: 1200, insurer_pays_sgd: 0, you_pay_sgd: 1200, excess_sgd: null },
  }),
  depends: makeScene("depends", {
    setting: "Day 2 · Niseko", caption: "You twist your knee snowboarding", pose: "hurt", props: ["snowboard"],
    clauses: [C.winterSports, C.medical, C.medicalExcess],
    depends_on: "Were you snowboarding on a marked trail?", do_now: ["Keep the resort's incident report"],
    if_yes: { outcome: "covered", payout_sgd: 1400, you_pay_sgd: 100 },
  }),
  dependsNoAmount: makeScene("depends", {
    setting: "Day 4 · Niseko", caption: "Your phone disappears in a crowded ski bus", pose: "worried", props: ["phone"],
    clauses: [C.fwdBaggage], depends_on: "Was the phone on you when it was taken?",
    if_yes: { outcome: "partial", payout_sgd: null, you_pay_sgd: null },
  }),
  disputed: makeScene("disputed", {
    setting: "Day 6 · Niseko", caption: "Mum's diabetes flares up and she is rushed to hospital", background_id: "hospital",
    clauses: [C.medical, C.preExistingExclusion, C.preExisting], dispute: medicationDispute,
  }),
  vague: makeScene("vague", {
    setting: "Day 3 · Niseko", caption: "You fall snowboarding between two marked runs", props: ["snowboard"],
    label: "Vague policy", clauses: [C.winterSports], dispute: trailDispute,
  }),
  twoLimits: makeScene("vague", {
    setting: "Day 5 · Niseko", caption: "Your camera is stolen from your jacket pocket", props: ["camera"],
    label: "Policy gives two different limits", clauses: [C.singlifeBaggage], dispute: twoLimitsDispute,
    notes: ["Section 19: Summary table: S$600 per article (Plus). Clause text: S$700 for any article."],
  }),
  unverifiedCitation: makeScene("unverified", {
    pose: "hurt", props: ["snowboard"], clauses: [C.medical],
    unverified_reason: "citation", citation_fixes: fakeCitation,
    notes: ["The advocate cited clause 9.9, which is not in your policy, even after a retry, so this answer is hidden."],
  }),
  unverifiedZeroPayout: makeScene("unverified", {
    setting: "Day 1 · Niseko", caption: "Your train is delayed by 4 hours", background_id: "airport", pose: "worried",
    clauses: [C.delay], unverified_reason: "zero_payout",
    notes: ["The lawyers say it is paid, but the policy's numbers give $0."],
  }),
  unverifiedNoBenefit: makeScene("unverified", {
    setting: "Day 3 · Niseko", caption: "You need an ambulance on the slopes", pose: "hurt", clauses: [C.preApproval],
    unverified_reason: "no_benefit", notes: ["Both lawyers say it is paid, but neither cites a benefit clause."],
  }),
  incomplete: makeScene("incomplete", {
    setting: "Day 7 · Niseko", caption: "Your suitcase doesn't arrive in Sapporo", background_id: "airport",
    props: ["suitcase"], clauses: [], notes: ["The insurer agent failed: Gemini is overloaded right now."],
  }),
} satisfies Record<string, Scene>;

export function makeResult(scenes: Scene[]): RunResult {
  return {
    policy_name: "Test scenes", plan: null, plan_assumed: false,
    trip: { destination: "Niseko", duration_days: 7 }, scenes,
    labels: { mode: "replay", source: "seeded", injected: false, fixture: true },
    fallbacks: [], cached: [],
    trace_by_role: {},
    trace_totals: { calls: 0, input_tokens: 0, output_tokens: 0, latency_ms: 0, est_cost_usd: 0 },
  };
}
