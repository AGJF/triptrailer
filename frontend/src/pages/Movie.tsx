import { useReducedMotion } from "motion/react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Button, Page, Title } from "../components/ui";
import { OUTCOME_STYLE } from "../lib/outcomes";
import type { RunResult } from "../lib/types";
import { pauseHint, pausesAutoplay } from "../scenes/beats";
import { scenesByDay } from "../scenes/clauses";
import { Drawer } from "../scenes/Drawer";
import { SceneView } from "../scenes/SceneView";
import { NO_LINK, type PdfLink } from "../lib/pdf";

/** How long a finished scene stays on screen before autoplay moves on. */
const HOLD_MS = 3000;

/** Fields that take typing: arrows and Space belong to them, not to the player. */
const TYPING = new Set(["INPUT", "TEXTAREA", "SELECT"]);
/** Focused controls that Space already presses. */
const PRESSABLE = new Set(["BUTTON", "A", "SUMMARY"]);

/**
 * The premiere: plays the run's scenes one at a time, in trip order. Autoplay moves on after each
 * scene, stops on scenes that ask the user to act (D25), and rolls the credits after the last one. Keys: ← → change scene, Space toggles
 * autoplay, Esc closes the drawer.
 */
export function Movie({ result, startAt = 0, freezeAtBeat, pdfLink = () => NO_LINK, onCredits }: {
  result: RunResult; startAt?: number; freezeAtBeat?: number; pdfLink?: (page: number) => PdfLink; onCredits?: () => void;
}) {
  const reduced = useReducedMotion();
  const scenes = useMemo(() => scenesByDay(result.scenes), [result.scenes]);
  const [index, setIndex] = useState(Math.max(0, Math.min(startAt, scenes.length - 1)));
  const [autoplay, setAutoplay] = useState(!reduced && !freezeAtBeat);
  const [finishedAt, setFinishedAt] = useState<number | null>(null);
  const [pausedAt, setPausedAt] = useState<number | null>(null);
  const [drawer, setDrawer] = useState<{ clauseId: string | null } | null>(null);
  const scene = scenes[index];
  const plan = result.plan ? ` · ${result.plan} plan${result.plan_assumed ? " (assumed)" : ""}` : "";
  const last = scenes.length - 1;

  const go = useCallback((to: number) => {
    setIndex(Math.max(0, Math.min(to, last)));
    setPausedAt(null);
  }, [last]);

  // A finished scene either stops autoplay (it asks the user to act, or it is the last one) or
  // moves on after a short hold. Pressing play on a stopped scene moves on from it.
  const autoplayRef = useRef(autoplay);
  useEffect(() => {
    autoplayRef.current = autoplay;
  }, [autoplay]);

  const onFinished = useCallback(() => {
    setFinishedAt(index);
    if (!autoplayRef.current) return;
    if (pausesAutoplay(scenes[index])) {
      setAutoplay(false);
      setPausedAt(index);
    } else if (index === last && !onCredits) {
      setAutoplay(false);
    }
  }, [index, last, scenes, onCredits]);

  useEffect(() => {
    if (!autoplay || finishedAt !== index || drawer) return;
    if (index === last && !onCredits) return;
    const timer = setTimeout(() => (index === last ? onCredits?.() : go(index + 1)), HOLD_MS);
    return () => clearTimeout(timer);
  }, [autoplay, finishedAt, index, drawer, last, go, onCredits]);

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (drawer || event.altKey || event.ctrlKey || event.metaKey) return;
      const target = event.target instanceof HTMLElement ? event.target : null;
      if (target && (TYPING.has(target.tagName) || target.isContentEditable)) return;
      if (event.key === "ArrowRight") go(index + 1);
      else if (event.key === "ArrowLeft") go(index - 1);
      else if (event.key === " " && !(target && (PRESSABLE.has(target.tagName) || target.getAttribute("role") === "button"))) {
        event.preventDefault();
        setAutoplay((on) => !on);
      }
    }
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [drawer, index, go]);

  return (
    <Page>
      <div className="flex flex-wrap items-end justify-between gap-3">
        <Title kicker="The premiere">{result.policy_name ?? "Your trailer"}</Title>
        <p className="text-sm text-muted">{result.trip.destination}{plan}</p>
      </div>

      <div className="mt-6">
        <SceneView key={scene.scenario_id} scene={scene} freezeAtBeat={freezeAtBeat} onFinished={onFinished}
          pdfLink={pdfLink} onReadMore={(clauseId) => setDrawer({ clauseId })} />
      </div>

      <div className="mt-6 flex flex-wrap items-center gap-3">
        <Button variant="secondary" onClick={() => setAutoplay((on) => !on)} ariaPressed={autoplay}>
          {autoplay ? <><span aria-hidden>❚❚</span> Pause</> : <><span aria-hidden>▶</span> Autoplay</>}
        </Button>
        <Button variant="secondary" onClick={() => setDrawer({ clauseId: null })}>Read more</Button>
        {pausedAt === index && (
          <p role="status" className="text-base font-semibold text-gold">{pauseHint(scene.outcome)}</p>
        )}
      </div>

      <nav className="mt-6 grid grid-cols-[auto_1fr_auto] items-center gap-3" aria-label="Scenes">
        <Button variant="secondary" onClick={() => go(index - 1)} disabled={index === 0}>← Back</Button>
        <ol className="flex flex-wrap justify-center gap-2">
          {scenes.map((s, i) => (
            <li key={s.scenario_id}>
              <button type="button" onClick={() => go(i)} aria-current={i === index ? "step" : undefined}
                aria-label={`Scene ${i + 1}: ${OUTCOME_STYLE[s.outcome].label}`}
                className={`h-3 w-3 rounded-full ${i === index ? OUTCOME_STYLE[s.outcome].solid : "bg-line"}`} />
            </li>
          ))}
        </ol>
        {index === last && onCredits
          ? <Button onClick={onCredits}>Roll credits →</Button>
          : <Button onClick={() => go(index + 1)} disabled={index === last}>Next →</Button>}
      </nav>
      <p className="mt-3 text-center text-sm text-muted">← → change scene · Space plays or pauses</p>

      {drawer && (
        <Drawer scene={scene} labels={result.labels} focusClauseId={drawer.clauseId} pdfLink={pdfLink} onClose={() => setDrawer(null)} />
      )}
    </Page>
  );
}
