import { describe, expect, it } from "vitest";
import type { ClauseRef } from "../lib/types";
import { clauseTitle, decidingClause, orderClauses, rejectionText, scenesByDay, shortQuote, splitAtQuote } from "./clauses";
import { makeScene } from "./fixtures";

const clause = (id: string, section: string, type: ClauseRef["type"], text = "Some wording."): ClauseRef =>
  ({ id, section, page: 1, text, quote: text, type });

const defYou = clause("def-you", "Definitions", "definition", "You or your means the insured person.");
const valuables = clause("1.5", "Definitions", undefined, "“Valuables” means jewellery, watches and mobile phones.");
const medical = clause("2.1", "Medical expenses overseas", "benefit");
const unattended = clause("4.3", "Baggage", "exclusion", "We will not pay for valuables left unattended, including valuables left in a locked vehicle.");

describe("clause titles", () => {
  it("names definitions by their term instead of the internal id", () => {
    expect(clauseTitle(defYou)).toBe("Definition: “you”");
    expect(clauseTitle(clause("def-public-transport", "Definitions", "definition"))).toBe("Definition: “public transport”");
  });

  it("reads the term from the definition text, even in runs recorded without clause types", () => {
    expect(clauseTitle(valuables)).toBe("Definition: “Valuables”");
    expect(clauseTitle(medical)).toBe("Clause 2.1");
    expect(clauseTitle(clause("Section 19-benefit-1", "Loss or Damage of Baggage", "benefit"))).toBe("Section 19");
  });
});

describe("clause order", () => {
  it("puts the benefit clause first and definitions last, keeping the rest in cited order", () => {
    const ordered = orderClauses([defYou, unattended, medical, valuables]);
    expect(ordered.map((c) => c.id)).toEqual(["2.1", "4.3", "def-you", "1.5"]);
  });
});

describe("deciding clause", () => {
  it("explains a not-covered verdict with the exclusion, not a definition", () => {
    const scene = makeScene("not_covered", { clauses: [valuables, unattended, defYou] });
    expect(decidingClause(scene)?.id).toBe("4.3");
  });

  it("is only shown for not-covered scenes", () => {
    expect(decidingClause(makeScene("covered", { clauses: [unattended] }))).toBeNull();
  });

  it("shortens long quotes at a word", () => {
    const short = shortQuote(unattended.quote, 50);
    expect(short).toBe("We will not pay for valuables left unattended…");
  });
});

describe("rejected citation", () => {
  it("names the clause the checker rejected", () => {
    expect(rejectionText({ role: "advocate", clause_id: "9.9", problem: "no_such_clause" })).toBe("✗ Clause 9.9 — not in your policy");
    expect(rejectionText({ role: "insurer", clause_id: "2.1", problem: "quote_not_found" })).toBe("✗ Quote not in Clause 2.1");
  });
});

describe("scene order", () => {
  it("plays scenes in trip order by day, keeping undated scenes at the end", () => {
    const scenes = [
      makeScene("covered", { scenario_id: "s1", day: 3 }),
      makeScene("partial", { scenario_id: "s2", day: null }),
      makeScene("partial", { scenario_id: "s3", day: 1 }),
      makeScene("not_covered", { scenario_id: "s4", day: 3 }),
    ];
    expect(scenesByDay(scenes).map((s) => s.scenario_id)).toEqual(["s3", "s1", "s4", "s2"]);
  });
});

describe("splitAtQuote", () => {
  it("finds the quote ignoring case", () => {
    expect(splitAtQuote("We pay for Injury abroad.", "injury abroad")).toEqual(["We pay for ", "Injury abroad", "."]);
  });
  it("returns null when the quote isn't in the text", () => {
    expect(splitAtQuote("We pay for injury.", "illness")).toBeNull();
  });
});
