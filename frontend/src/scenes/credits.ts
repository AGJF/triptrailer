import type { ClauseRef, Outcome, RunResult, Scene } from "../lib/types";
import { clauseTitle, decidingQuote, isDefinition, orderClauses, scenesByDay } from "./clauses";
import { moneyView } from "./money";

/** Outcomes in the order the credits list them: answers first, then the scenes that need the user. */
export const OUTCOME_ORDER: Outcome[] = ["covered", "partial", "not_covered", "depends", "disputed", "vague", "unverified", "incomplete"];

/** How many scenes ended with each outcome; outcomes with no scenes are left out. */
export function outcomeCounts(scenes: Scene[]): { outcome: Outcome; count: number }[] {
  return OUTCOME_ORDER
    .map((outcome) => ({ outcome, count: scenes.filter((s) => s.outcome === outcome).length }))
    .filter((c) => c.count > 0);
}

export interface Gap {
  scene: Scene;
  estimatedCost: number;
  /** What the user pays, from the Verifier's money; null when the policy's numbers can't say. */
  youPay: number | null;
}

/** Scenes where the policy pays less than the estimated cost, in trip order. */
export function gaps(scenes: Scene[]): Gap[] {
  return scenesByDay(scenes).flatMap((scene) => {
    if (scene.outcome !== "partial" && scene.outcome !== "not_covered") return [];
    const bar = moneyView(scene).bar;
    return bar ? [{ scene, estimatedCost: bar.estimatedCost, youPay: bar.youPay }] : [];
  });
}

/** Every scene's do-now steps in trip order, each step once. */
export function claimChecklist(scenes: Scene[]): string[] {
  const seen = new Set<string>();
  return scenesByDay(scenes).flatMap((s) => s.do_now).filter((step) => {
    const key = step.trim().toLowerCase();
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });
}

export interface InsurerQuestion {
  question: string;
  /** The clauses the question is about: each lawyer's deciding clause, or the shared one. */
  clauses: ClauseRef[];
  scene: Scene;
}

/** The questions to send the insurer: disputed and vague scenes only (Depends asks the user, not the insurer). */
export function insurerQuestions(scenes: Scene[]): InsurerQuestion[] {
  return scenesByDay(scenes).flatMap((scene) => {
    if ((scene.outcome !== "disputed" && scene.outcome !== "vague") || !scene.dispute) return [];
    const deciding = [decidingQuote(scene.dispute.advocate, scene.clauses), decidingQuote(scene.dispute.insurer, scene.clauses)]
      .filter((c): c is ClauseRef => c !== null);
    const ordered = orderClauses(scene.clauses);
    const fallback = ordered.find((c) => !isDefinition(c)) ?? ordered[0];
    const clauses = deciding.length > 0 ? deciding : fallback ? [fallback] : [];
    return [{ question: scene.dispute.insurer_question, clauses: clauses.filter((c, i) => clauses.findIndex((d) => d.id === c.id) === i), scene }];
  });
}

export function questionsText(questions: InsurerQuestion[]): string {
  return questions.map((q, i) => `${i + 1}. ${q.question}${q.clauses.length ? ` (${q.clauses.map(clauseTitle).join(", ")})` : ""}`).join("\n");
}

/** The pipeline's agents as film crew, in the order they work. */
const CREW: { key: string; role: string; agent: string }[] = [
  { key: "plan_detector", role: "Casting", agent: "Plan detector" },
  { key: "reader", role: "Script supervisor", agent: "Reader · text pass" },
  { key: "reader_numbers", role: "Script supervisor", agent: "Reader · numbers pass" },
  { key: "trip_parser", role: "Location scout", agent: "Trip parser" },
  { key: "scriptwriter", role: "Screenwriter", agent: "Scriptwriter" },
  { key: "advocate", role: "Lawyer for you", agent: "Advocate" },
  { key: "insurer", role: "Lawyer for the insurer", agent: "Insurer's lawyer" },
  { key: "verifier", role: "Fact-checker", agent: "Verifier" },
  { key: "director", role: "Director", agent: "Director" },
];

export type CrewWork =
  | { kind: "calls"; models: string[]; calls: number; tokens: number; seconds: number; backup: boolean }
  | { kind: "cached" }
  | { kind: "code" };

export interface CrewMember {
  role: string;
  agent: string;
  work: CrewWork;
}

/** The crew roll from the run's trace. Roles with no calls and no cache entry are left out. */
export function crewRoll(result: RunResult): CrewMember[] {
  return CREW.flatMap(({ key, role, agent }): CrewMember[] => {
    if (key === "verifier") return [{ role, agent, work: { kind: "code" } }];
    const trace = result.trace_by_role[key];
    if (trace && trace.calls > 0) {
      return [{ role, agent, work: {
        kind: "calls", models: trace.models, calls: trace.calls, tokens: trace.input_tokens + trace.output_tokens,
        seconds: Math.round(trace.latency_ms / 1000), backup: result.fallbacks.includes(key),
      } }];
    }
    return result.cached.includes(key) ? [{ role, agent, work: { kind: "cached" } }] : [];
  });
}
