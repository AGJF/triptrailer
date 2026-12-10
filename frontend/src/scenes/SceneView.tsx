import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { useEffect, useMemo, useState, type ReactNode } from "react";
import type { Scene } from "../lib/types";
import { beatsFor, type Beat } from "./beats";
import { clauseTitle, decidingClause, isDefinition, orderClauses, rejectionText, shortQuote } from "./clauses";
import { Background } from "./kit/backgrounds";
import { ClauseChip, DoNowCallout, VerdictCallout } from "./kit/callouts";
import { Checker, Traveller, type CheckerState } from "./kit/characters";
import { GROUND_Y, SCENE_H, SCENE_W } from "./kit/ids";
import { Prop } from "./kit/props";
import { MoneyBar } from "./MoneyBar";

/** How long each beat stays before the next one starts, in milliseconds. */
const BEAT_MS: Record<Beat, number> = {
  background: 400, traveller_enters: 900, event: 1800,
  checker_scans: 1100, citation_rejected: 1400, lawyer_retries: 1200, citation_accepted: 1200,
  verdict: 1200, money: 1600, clause_chip: 900, do_now: 1800,
  clause_highlight: 1800, advocate_argues: 2200, insurer_argues: 2200, checker_verifies: 1400,
  lawyers_shrug: 1800, outcome_label: 1200, insurer_question: 2400, depends_question: 2400, reason: 1800,
};

/**
 * Plays one scene: its beats appear one after another in a 16:9 frame, with the money, clause
 * and do-now details underneath. With reduced motion, everything is shown at once.
 */
export function SceneView({ scene, onFinished, freezeAtBeat }: { scene: Scene; onFinished?: () => void; freezeAtBeat?: number }) {
  const reduced = useReducedMotion();
  const beats = useMemo(() => beatsFor(scene), [scene]);
  const [shownCount, setShownCount] = useState(freezeAtBeat ?? (reduced ? beats.length : 1));

  useEffect(() => {
    if (freezeAtBeat) return;
    if (shownCount >= beats.length) {
      onFinished?.();
      return;
    }
    const timer = setTimeout(() => setShownCount((n) => n + 1), BEAT_MS[beats[shownCount - 1]]);
    return () => clearTimeout(timer);
  }, [shownCount, beats, onFinished, freezeAtBeat]);

  const shown = (beat: Beat) => {
    const at = beats.indexOf(beat);
    return at !== -1 && at < shownCount;
  };

  const checker: CheckerState | null = !beats.includes("checker_scans") || !shown("checker_scans") ? null
    : shown("citation_accepted") ? "accept" : shown("citation_rejected") ? "reject" : "scan";
  const pose = scene.outcome === "covered" && shown("verdict") ? "happy" : scene.pose;
  const clauses = useMemo(() => orderClauses(scene.clauses), [scene.clauses]);
  const reason = decidingClause(scene);
  const enter = reduced ? { x: 0 } : { x: -700 };

  return (
    <div>
      <div className="overflow-hidden rounded-[16px] border border-line bg-paper shadow-[var(--shadow-card)]">
        <div className="relative aspect-video">
          <svg viewBox={`0 0 ${SCENE_W} ${SCENE_H}`} className="absolute inset-0 h-full w-full" role="img"
            aria-label={`${scene.setting}: ${scene.caption}`}>
            <motion.g style={{ transformOrigin: "50% 50%" }} initial={{ scale: 1 }}
              animate={reduced ? undefined : { scale: 1.04 }} transition={{ duration: 12, ease: "linear" }}>
              <Background id={scene.background_id} />
            </motion.g>
            {shown("traveller_enters") && (
              <motion.g initial={enter} animate={{ x: 0 }} transition={{ duration: 0.9, ease: "easeOut" }}>
                <g transform={`translate(520 ${GROUND_Y}) scale(1.6)`}><Traveller pose={pose} /></g>
              </motion.g>
            )}
            {shown("event") && scene.props.slice(0, 3).map((id, i) => (
              <motion.g key={id} initial={{ opacity: 0, y: -30 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: i * 0.15 }}>
                <g transform={`translate(${820 + i * 170} ${GROUND_Y - 70}) scale(1.3)`}><Prop id={id} /></g>
              </motion.g>
            ))}
            {checker && (
              <motion.g initial={reduced ? { x: 0 } : { x: 500 }} animate={{ x: 0 }} transition={{ duration: 0.6 }}>
                <g transform={`translate(1290 ${GROUND_Y}) scale(1.3)`}><Checker state={checker} /></g>
              </motion.g>
            )}
          </svg>

          <p className="absolute left-4 top-4 rounded-full border border-line bg-paper/90 px-3 py-1 text-sm font-semibold uppercase tracking-[0.2em] text-gold">
            {scene.setting}
          </p>

          <AnimatePresence>
            {(shown("verdict") || shown("outcome_label")) && (
              <motion.div key="verdict" className="absolute right-4 top-4 flex origin-top-right scale-75 flex-col items-end sm:scale-100"
                initial={{ opacity: 0, scale: 0.6 }} animate={{ opacity: 1, scale: 1 }} transition={{ type: "spring", bounce: 0.4 }}>
                <VerdictCallout outcome={scene.outcome} label={scene.label} />
                {reason && (
                  <p className="mt-2 rounded-[12px] border border-line bg-paper px-3 py-2 text-sm text-ink">
                    “{shortQuote(reason.quote, 48)}” <span className="font-semibold text-gold">· {clauseTitle(reason)}</span>
                  </p>
                )}
              </motion.div>
            )}
          </AnimatePresence>

          {checker && <CheckerNote state={checker} rejected={rejectionText(scene.citation_fixes[0])}
            retrying={shown("lawyer_retries") && !shown("citation_accepted")} />}
        </div>

        <motion.p initial={false} animate={{ opacity: shown("event") ? 1 : 0, y: shown("event") ? 0 : 16 }}
          transition={{ duration: 0.3 }} aria-hidden={!shown("event")}
          className="border-t border-line px-4 py-3 text-center font-display text-[28px] leading-tight tracking-wide text-ink sm:text-[40px]">
          {scene.caption}
        </motion.p>
      </div>

      <div className="mt-4 space-y-3">
        <Reveal when={shown("money") || shown("reason")}><MoneyBar scene={scene} /></Reveal>
        <Reveal when={shown("clause_chip")}>
          <div className="flex flex-wrap gap-2">
            {clauses.map((clause) => (
              <ClauseChip key={clause.id} title={clauseTitle(clause)} section={isDefinition(clause) ? undefined : clause.section}
                page={clause.page} />
            ))}
          </div>
        </Reveal>
        <Reveal when={shown("do_now")}><DoNowCallout steps={scene.do_now} /></Reveal>
      </div>
    </div>
  );
}

/** What the checker is saying while it checks a citation. */
function CheckerNote({ state, rejected, retrying }: { state: CheckerState; rejected: string; retrying: boolean }) {
  const text = retrying ? "↻ The lawyer tries again with a real clause…"
    : state === "reject" ? rejected : state === "accept" ? "✓ Found in your policy" : "Checking the quote…";
  const tone = retrying ? "border-gold text-gold" : state === "reject" ? "border-notcovered text-notcovered"
    : state === "accept" ? "border-covered text-covered" : "border-line text-ink";
  return (
    <motion.p key={text} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }}
      className={`absolute bottom-24 right-4 rounded-[12px] border-2 bg-paper/90 px-3 py-2 text-sm font-semibold sm:bottom-32 sm:text-base ${tone}`}>
      {text}
    </motion.p>
  );
}

function Reveal({ when, children }: { when: boolean; children: ReactNode }) {
  return (
    <AnimatePresence initial={false}>
      {when && (
        <motion.div initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.3 }}>
          {children}
        </motion.div>
      )}
    </AnimatePresence>
  );
}
