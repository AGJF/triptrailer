// Mirrors backend/app/schemas.py (only the fields the UI uses).

export type Outcome =
  | "covered"
  | "partial"
  | "not_covered"
  | "depends"
  | "disputed"
  | "vague"
  | "unverified"
  | "incomplete";

export interface Citation {
  clause_id: string;
  quote: string;
}

export interface Verdict {
  role: "advocate" | "insurer";
  outcome: "covered" | "partial" | "not_covered";
  claimed_payout_sgd: number | null;
  citations: Citation[];
  reasoning: string;
  conditions_to_claim: string[];
  depends_on: string | null;
  wording_unclear: boolean;
}

export interface ClauseRef {
  id: string;
  section: string;
  page: number;
  text: string;
  quote: string;
  type?: "benefit" | "exclusion" | "condition" | "limit" | "definition" | null;
}

/** What a Depends scene becomes if the traveller's answer is yes, worked out by the Verifier. */
export interface IfYes {
  outcome: "covered" | "partial" | "not_covered";
  payout_sgd: number | null;
  you_pay_sgd: number | null;
}

/** A citation the Verifier rejected and sent back to the lawyer. */
export interface CitationFix {
  role: "advocate" | "insurer";
  clause_id: string;
  problem: "no_such_clause" | "quote_not_found";
}

export interface MoneyMeter {
  estimated_cost_sgd: number;
  insurer_pays_sgd: number | null;
  you_pay_sgd: number | null;
  excess_sgd: number | null;
}

export interface Dispute {
  advocate_bubble: string;
  insurer_bubble: string;
  insurer_question: string;
  advocate: Verdict;
  insurer: Verdict;
}

export interface Scene {
  scenario_id: string;
  day?: number | null;
  outcome: Outcome;
  label: string | null;
  background_id: string;
  pose: string;
  props: string[];
  setting: string;
  caption: string;
  money: MoneyMeter;
  clauses: ClauseRef[];
  do_now: string[];
  depends_on: string | null;
  notes: string[];
  dispute: Dispute | null;
  unverified_reason: "citation" | "zero_payout" | "no_benefit" | null;
  citation_fixes: CitationFix[];
  if_yes?: IfYes | null;
}

export interface RunLabels {
  mode: "live" | "replay";
  source: "real" | "seeded";
  injected: boolean;
  /** Development only: handmade test scenes, not a run of any kind. */
  fixture?: boolean;
}

export interface RunResult {
  policy_name: string | null;
  plan: string | null;
  plan_assumed: boolean;
  trip: { destination: string; duration_days: number | null };
  scenes: Scene[];
  labels: RunLabels;
  fallbacks: string[];
  cached: string[];
  trace_by_role: Record<string, TraceTotals & { models: string[] }>;
  trace_totals: TraceTotals;
  /** SHA-256 of the policy PDF the run read; older recordings have none. */
  pdf_sha256?: string | null;
}

export interface TraceTotals {
  calls: number;
  input_tokens: number;
  output_tokens: number;
  latency_ms: number;
  est_cost_usd: number | null;
}

export type Stage = "reader" | "trip_parser" | "scriptwriter" | "debates" | "verifier" | "director";

export interface RunEvent {
  type: "stage_started" | "stage_done" | "retry" | "scene_verified" | "scene_ready" | "error" | "done";
  mode: "live" | "replay";
  t?: number;
  stage?: Stage;
  total?: number;
  done?: number;
  scenario_id?: string;
  outcome?: Outcome;
  role?: string;
  kind?: "busy";
  message?: string;
  problems?: string[];
  scenarios?: { id: string; title: string }[];
  error?: string;
  result?: RunResult;
}

export interface Upload {
  upload_id: string;
  plans: string[];
  pages: number;
  seeded: boolean;
}
