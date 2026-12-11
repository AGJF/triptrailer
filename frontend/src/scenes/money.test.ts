import { describe, expect, it } from "vitest";
import { FIXTURES } from "./fixtures";
import { ifYesText, moneyView } from "./money";

describe("moneyView", () => {
  it("shows no amounts at all on depends, disputed, vague, unverified and incomplete scenes", () => {
    for (const scene of [FIXTURES.depends, FIXTURES.disputed, FIXTURES.vague, FIXTURES.twoLimits, FIXTURES.unverifiedCitation,
      FIXTURES.unverifiedZeroPayout, FIXTURES.incomplete]) {
      expect(moneyView(scene).bar, scene.scenario_id).toBeNull();
    }
  });

  it("shows the Verifier's split for a normal claim", () => {
    expect(moneyView(FIXTURES.covered).bar).toEqual({ estimatedCost: 1500, insurerPays: 1400, youPay: 100, insurerShare: 1400 / 1500 });
    expect(moneyView(FIXTURES.partial).bar).toMatchObject({ insurerPays: 500, youPay: 700 });
  });

  it("a fixed allowance above the estimate pays the full allowance and you pay nothing", () => {
    expect(moneyView(FIXTURES.allowanceAboveEstimate).bar).toEqual({ estimatedCost: 120, insurerPays: 200, youPay: 0, insurerShare: 1 });
  });

  it("with no computable payout, shows the cost and a dash instead of guessing", () => {
    expect(moneyView(FIXTURES.itemTypeLimit).bar).toEqual({ estimatedCost: 1400, insurerPays: null, youPay: null, insurerShare: 0 });
  });

  it("not covered: the insurer pays $0 and you pay the whole estimate", () => {
    expect(moneyView(FIXTURES.notCovered).bar).toMatchObject({ insurerPays: 0, youPay: 1200, insurerShare: 0 });
  });

  it("passes every note through exactly as the Verifier wrote it", () => {
    for (const scene of Object.values(FIXTURES)) {
      expect(moneyView(scene).notes).toEqual(scene.notes);
    }
  });

  it("puts a depends scene's amount only in its If yes line", () => {
    expect(ifYesText(FIXTURES.depends.if_yes!)).toBe("If yes → ✓ Covered, insurer pays S$1,400");
    expect(ifYesText(FIXTURES.dependsNoAmount.if_yes!)).toBe("If yes → ◐ Partly covered");
  });
});
