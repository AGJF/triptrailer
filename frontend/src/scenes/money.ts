import { money, OUTCOME_STYLE } from "../lib/outcomes";
import type { IfYes, Outcome, Scene } from "../lib/types";

/**
 * Outcomes that never show amounts: the lawyers disagree, the wording is unclear, there is no
 * trustworthy answer, or (depends) the amount belongs to the "If yes" line only.
 */
const NO_AMOUNTS: Outcome[] = ["depends", "disputed", "vague", "unverified", "incomplete"];

export interface MoneyBar {
  estimatedCost: number;
  /** null when the policy's numbers can't give an honest figure (shown as "—"). */
  insurerPays: number | null;
  youPay: number | null;
  /** Share of the estimated cost the insurer pays, 0 to 1, for the bar's width. */
  insurerShare: number;
}

export interface MoneyView {
  /** null when this scene must show no amounts at all. */
  bar: MoneyBar | null;
  /** The Verifier's notes, shown exactly as written. */
  notes: string[];
}

/**
 * What the money bar shows for a scene. Branches only on the outcome and the numbers, never on
 * the wording of a note, so rewording a note can't change the maths shown.
 */
export function moneyView(scene: Scene): MoneyView {
  if (NO_AMOUNTS.includes(scene.outcome)) return { bar: null, notes: scene.notes };

  const cost = scene.money.estimated_cost_sgd;
  const pays = scene.money.insurer_pays_sgd;
  let youPay: number | null;
  if (pays == null) youPay = null;
  else if (pays >= cost) youPay = 0;
  else youPay = scene.money.you_pay_sgd ?? cost - pays;

  const insurerShare = pays == null || cost <= 0 ? 0 : Math.min(1, pays / cost);
  return { bar: { estimatedCost: cost, insurerPays: pays, youPay, insurerShare }, notes: scene.notes };
}

/** The Depends scene's "If yes" line: the Verifier's outcome, plus the insurer's payout when it could be computed. */
export function ifYesText(ifYes: IfYes): string {
  const style = OUTCOME_STYLE[ifYes.outcome];
  const pays = ifYes.payout_sgd != null && ifYes.outcome !== "not_covered" ? `, insurer pays ${money(ifYes.payout_sgd)}` : "";
  return `If yes → ${style.icon} ${style.label}${pays}`;
}
