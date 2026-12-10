import type { Outcome } from "./types";

/** Each outcome's colour, icon and label (CLAUDE.md design spec): never colour alone. */
export const OUTCOME_STYLE: Record<Outcome, { label: string; icon: string; chip: string; solid: string; text: string }> = {
  covered: { label: "Covered", icon: "✓", chip: "bg-covered/10 text-covered", solid: "bg-covered", text: "text-covered" },
  partial: { label: "Partly covered", icon: "◐", chip: "bg-partial/10 text-partial", solid: "bg-partial", text: "text-partial" },
  not_covered: { label: "Not covered", icon: "✗", chip: "bg-notcovered/10 text-notcovered", solid: "bg-notcovered", text: "text-notcovered" },
  depends: { label: "Depends on you", icon: "?", chip: "bg-depends/10 text-depends", solid: "bg-depends", text: "text-depends" },
  disputed: { label: "Disputed", icon: "⚖", chip: "bg-amber/10 text-amber", solid: "bg-amber", text: "text-amber" },
  vague: { label: "Vague policy", icon: "≈", chip: "bg-amber/10 text-amber", solid: "bg-amber", text: "text-amber" },
  unverified: { label: "Couldn't verify", icon: "!", chip: "bg-grey/10 text-grey", solid: "bg-grey", text: "text-grey" },
  incomplete: { label: "Couldn't finish", icon: "…", chip: "bg-grey/10 text-grey", solid: "bg-grey", text: "text-grey" },
};

export const money = (value: number | null | undefined) =>
  value == null ? "—" : `S$${value.toLocaleString("en-SG", { maximumFractionDigits: 0 })}`;
