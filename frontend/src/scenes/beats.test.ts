import { describe, expect, it } from "vitest";
import type { Outcome } from "../lib/types";
import { beatsFor, pauseHint, pausesAutoplay } from "./beats";
import { FIXTURES, makeScene } from "./fixtures";

const ALL_OUTCOMES: Outcome[] = ["covered", "partial", "not_covered", "depends", "disputed", "vague", "unverified", "incomplete"];

describe("beatsFor", () => {
  it("gives every outcome a sequence that starts with the background and shows its label or verdict", () => {
    for (const outcome of ALL_OUTCOMES) {
      const beats = beatsFor(makeScene(outcome));
      expect(beats[0], outcome).toBe("background");
      expect(beats.includes("verdict") || beats.includes("outcome_label"), outcome).toBe(true);
    }
  });

  it("trip scenes follow the spec order and only show do-now steps when there are some", () => {
    expect(beatsFor(FIXTURES.covered)).toEqual(
      ["background", "traveller_enters", "event", "verdict", "money", "clause_chip", "do_now"]);
    expect(beatsFor(FIXTURES.notCovered)).not.toContain("do_now");
  });

  it("a caught and fixed citation plays ✗ → retry → ✓ before the verdict", () => {
    const beats = beatsFor(FIXTURES.coveredWithFix);
    expect(beats.slice(3, 7)).toEqual(["checker_scans", "citation_rejected", "lawyer_retries", "citation_accepted"]);
    expect(beats.indexOf("citation_accepted")).toBeLessThan(beats.indexOf("verdict"));
  });

  it("disputed starts on the highlighted clause, then both lawyers, then the question and its clause", () => {
    expect(beatsFor(FIXTURES.disputed)).toEqual(
      ["background", "clause_highlight", "advocate_argues", "insurer_argues", "checker_verifies", "outcome_label",
        "insurer_question", "clause_chip"]);
  });

  it("vague scenes shrug instead of arguing and never show money", () => {
    const beats = beatsFor(FIXTURES.vague);
    expect(beats).toContain("lawyers_shrug");
    expect(beats).not.toContain("advocate_argues");
    expect(beats).not.toContain("money");
  });

  it("depends asks the user's question and has no money beat", () => {
    expect(beatsFor(FIXTURES.depends)).toContain("depends_question");
    expect(beatsFor(FIXTURES.depends)).not.toContain("money");
  });

  it("only an unverified citation plays the magnifier, and it ends on ✗ with no ✓", () => {
    const citation = beatsFor(FIXTURES.unverifiedCitation);
    expect(citation).toContain("citation_rejected");
    expect(citation).not.toContain("citation_accepted");
    expect(citation).not.toContain("money");
    for (const scene of [FIXTURES.unverifiedZeroPayout, FIXTURES.unverifiedNoBenefit, FIXTURES.incomplete]) {
      expect(beatsFor(scene), scene.scenario_id).not.toContain("checker_scans");
      expect(beatsFor(scene)).toContain("reason");
    }
  });
});

describe("pausesAutoplay (D25)", () => {
  it("waits on scenes that ask the user to act, and keeps playing clear answers", () => {
    const paused = ALL_OUTCOMES.filter((o) => pausesAutoplay(makeScene(o)));
    expect(paused).toEqual(["depends", "disputed", "vague"]);
  });
});

describe("pauseHint", () => {
  it("asks for the insurer question on debates and for the user's answer on depends", () => {
    expect(pauseHint("disputed")).toBe("Your turn: ask the insurer the question above");
    expect(pauseHint("vague")).toBe("Your turn: ask the insurer the question above");
    expect(pauseHint("depends")).toBe("Your turn: answer the question above");
  });
});
