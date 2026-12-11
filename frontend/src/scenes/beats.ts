import type { Outcome, Scene } from "../lib/types";

/** One step of a scene's animation, played in order (CLAUDE.md "Scenes"). */
export type Beat =
  | "background"
  | "traveller_enters"
  | "event"
  | "checker_scans"
  | "citation_rejected"
  | "lawyer_retries"
  | "citation_accepted"
  | "verdict"
  | "money"
  | "clause_chip"
  | "do_now"
  | "clause_highlight"
  | "advocate_argues"
  | "insurer_argues"
  | "checker_verifies"
  | "lawyers_shrug"
  | "outcome_label"
  | "insurer_question"
  | "depends_question"
  | "reason";

/** Scenes that ask the user to act, so autoplay waits for them (D25). */
const PAUSES: Outcome[] = ["disputed", "vague", "depends"];

export const pausesAutoplay = (scene: Scene) => PAUSES.includes(scene.outcome);

/** What the paused player asks the user to do. */
export function pauseHint(outcome: Outcome): string {
  return outcome === "depends" ? "Your turn: answer the question above" : "Your turn: ask the insurer the question above";
}

/** The checker catching a fake citation and the lawyer fixing it: ✗ → retry → ✓. */
const CITATION_FIXED: Beat[] = ["checker_scans", "citation_rejected", "lawyer_retries", "citation_accepted"];

export function beatsFor(scene: Scene): Beat[] {
  const fixed = scene.citation_fixes.length > 0 ? CITATION_FIXED : [];
  const doNow: Beat[] = scene.do_now.length > 0 ? ["do_now"] : [];

  switch (scene.outcome) {
    case "covered":
    case "partial":
    case "not_covered":
      return ["background", "traveller_enters", "event", ...fixed, "verdict", "money", "clause_chip", ...doNow];
    case "depends":
      return ["background", "traveller_enters", "event", ...fixed, "verdict", "depends_question", "clause_chip", ...doNow];
    case "disputed":
      return ["background", "clause_highlight", "advocate_argues", "insurer_argues", ...fixed, "checker_verifies",
        "outcome_label", "insurer_question", "clause_chip"];
    case "vague":
      return ["background", "clause_highlight", "lawyers_shrug", "outcome_label", "insurer_question", "clause_chip"];
    case "unverified":
      // Only a fake citation plays the magnifier, and it ends on ✗: the retry failed too.
      return scene.unverified_reason === "citation"
        ? ["background", "traveller_enters", "event", "checker_scans", "citation_rejected", "outcome_label", "reason"]
        : ["background", "traveller_enters", "event", "outcome_label", "reason"];
    case "incomplete":
      return ["background", "traveller_enters", "event", "outcome_label", "reason"];
  }
}
