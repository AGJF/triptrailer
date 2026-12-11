import { motion } from "motion/react";
import { money, OUTCOME_STYLE } from "../lib/outcomes";
import type { Scene } from "../lib/types";
import { moneyView } from "./money";

/**
 * Estimated cost split into what the insurer pays and what you pay. The numbers come from the
 * Verifier; the Verifier's notes are shown as written. Scenes without trustworthy amounts show
 * only their notes.
 */
export function MoneyBar({ scene }: { scene: Scene }) {
  const { bar, notes } = moneyView(scene);
  const style = OUTCOME_STYLE[scene.outcome];

  return (
    <div className="rounded-[16px] border border-line bg-panel p-4" aria-label="Money">
      {bar && (
        <>
          <div className="grid grid-cols-3 gap-3">
            <Figure label="Estimated cost" value={`${money(bar.estimatedCost)} est.`} />
            <Figure label="Insurer pays" value={money(bar.insurerPays)} tone={style.text} />
            <Figure label="You pay" value={money(bar.youPay)} />
          </div>
          <div className="mt-3 h-3 overflow-hidden rounded-full bg-line" role="img"
            aria-label={bar.insurerPays == null ? "Insurer's share not computed" : `Insurer pays ${Math.round(bar.insurerShare * 100)}% of the estimate`}>
            <motion.div className={`h-full rounded-full ${style.solid}`} initial={{ width: 0 }}
              animate={{ width: `${bar.insurerShare * 100}%` }} transition={{ duration: 0.6, ease: "easeOut" }} />
          </div>
        </>
      )}
      {notes.length > 0 && (
        <ul className={`${bar ? "mt-3" : ""} space-y-1`}>
          {notes.map((note) => (
            <li key={note} className="flex gap-2 text-sm text-muted">
              <span aria-hidden className="text-gold">ℹ</span>
              {note}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function Figure({ label, value, tone = "text-ink" }: { label: string; value: string; tone?: string }) {
  return (
    <div>
      <p className="text-sm text-muted">{label}</p>
      <p className={`text-base font-bold sm:text-xl ${tone}`}>{value}</p>
    </div>
  );
}
