import { describe, expect, it } from "vitest";
import { claimChecklist, crewRoll, gaps, insurerQuestions, outcomeCounts, questionsText } from "./credits";
import { FIXTURES, makeResult } from "./fixtures";

const call = (calls: number, models = ["gemini-3.5-flash-lite"]) =>
  ({ calls, input_tokens: 1000, output_tokens: 200, latency_ms: 2600, est_cost_usd: 0.001, models });

describe("credits", () => {
  it("counts outcomes in the credits order and leaves out empty ones", () => {
    const scenes = [FIXTURES.disputed, FIXTURES.covered, FIXTURES.partial, FIXTURES.coveredWithFix];
    expect(outcomeCounts(scenes)).toEqual([
      { outcome: "covered", count: 2 }, { outcome: "partial", count: 1 }, { outcome: "disputed", count: 1 },
    ]);
  });

  it("lists partly covered and not covered scenes as gaps, with the Verifier's amounts", () => {
    const found = gaps([FIXTURES.covered, FIXTURES.partial, FIXTURES.notCovered, FIXTURES.disputed]);
    expect(found.map((g) => g.scene.outcome).sort()).toEqual(["not_covered", "partial"]);
    const partial = found.find((g) => g.scene.outcome === "partial")!;
    expect(partial).toMatchObject({ estimatedCost: 1200, youPay: 700 });
  });

  it("merges do-now steps once each", () => {
    const a = { ...FIXTURES.covered, do_now: ["Keep receipts", "Get a police report"] };
    const b = { ...FIXTURES.partial, do_now: ["keep receipts ", "Call the hotline"] };
    expect(claimChecklist([a, b])).toEqual(["Keep receipts", "Get a police report", "Call the hotline"]);
  });

  it("collects insurer questions from disputed and vague scenes only", () => {
    const questions = insurerQuestions([FIXTURES.covered, FIXTURES.depends, FIXTURES.disputed, FIXTURES.vague]);
    expect(questions.map((q) => q.scene.outcome).sort()).toEqual(["disputed", "vague"]);
    expect(questions.find((q) => q.scene.outcome === "disputed")?.clauses.map((c) => c.id)).toEqual(["2.1", "7.1"]);
    expect(questions.find((q) => q.scene.outcome === "vague")?.clauses.map((c) => c.id)).toEqual(["6.1"]);
    expect(questionsText(questions)).toMatch(/^1\. .+\(Clause .+\)\n2\. /);
  });

  it("rolls the crew: cached roles, backup models and the code-only Verifier", () => {
    const result = {
      ...makeResult([FIXTURES.covered]),
      trace_by_role: { plan_detector: call(1), scriptwriter: call(1, ["gemini-3.5-flash-lite"]), advocate: call(4) },
      cached: ["reader", "reader_numbers"],
      fallbacks: ["scriptwriter"],
    };
    const roll = crewRoll(result);
    expect(roll.map((m) => m.agent)).toEqual([
      "Plan detector", "Reader · text pass", "Reader · numbers pass", "Scriptwriter", "Advocate", "Verifier",
    ]);
    expect(roll[1].work).toEqual({ kind: "cached" });
    expect(roll.find((m) => m.agent === "Scriptwriter")?.work).toMatchObject({ kind: "calls", backup: true });
    expect(roll.find((m) => m.agent === "Advocate")?.work).toMatchObject({ kind: "calls", calls: 4, tokens: 1200, seconds: 3, backup: false });
    expect(roll.find((m) => m.agent === "Verifier")?.work).toEqual({ kind: "code" });
  });
});
