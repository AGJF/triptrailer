import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { useEffect, useMemo, useState, type ReactNode } from "react";
import type { ClauseRef, Scene } from "../lib/types";
import { beatsFor, type Beat } from "./beats";
import { clauseTitle, decidingClause, decidingQuote, isDefinition, orderClauses, rejectionText, shortQuote } from "./clauses";
import { Background } from "./kit/backgrounds";
import { ClauseChip, DependsCard, DoNowCallout, QuestionCard, SpeechBubble, VerdictCallout } from "./kit/callouts";
import { Advocate, Checker, Insurer, Traveller, type CheckerState, type LawyerPose } from "./kit/characters";
import { GROUND_Y, SCENE_H, SCENE_W } from "./kit/ids";
import { Prop, Scale } from "./kit/props";
import { moneyView } from "./money";
import { MoneyBar } from "./MoneyBar";
import { PdfPage } from "./PdfPage";
import { NO_LINK, type PdfLink } from "../lib/pdf";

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
export function SceneView({ scene, onFinished, freezeAtBeat, pdfLink = () => NO_LINK, onReadMore }: {
  scene: Scene; onFinished?: () => void; freezeAtBeat?: number;
  pdfLink?: (page: number) => PdfLink; onReadMore?: (clauseId: string) => void;
}) {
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

  const debate = scene.outcome === "disputed" || scene.outcome === "vague";
  const verified = shown("checker_verifies");
  const checker: CheckerState | null = verified ? "accept" : !shown("checker_scans") ? null
    : shown("citation_accepted") ? "accept" : shown("citation_rejected") ? "reject" : "scan";
  const advocateArgues = shown("advocate_argues") && !shown("insurer_argues") && !verified;
  const insurerArgues = shown("insurer_argues") && !verified;
  const shrug = shown("lawyers_shrug");
  const advocatePose: LawyerPose = shrug ? "shrug" : advocateArgues ? "argue" : "standing";
  const insurerPose: LawyerPose = shrug ? "shrug" : insurerArgues ? "argue" : "standing";
  const tilt = verified ? 0 : shown("insurer_argues") ? 1 : shown("advocate_argues") ? -1 : 0;
  const captionShown = shown("event") || shown("clause_highlight");
  const view = moneyView(scene);
  const hasMoney = view.bar !== null || view.notes.length > 0;
  const dispute = scene.dispute;
  const disputeDependsOn = dispute ? dispute.advocate.depends_on ?? dispute.insurer.depends_on : null;
  const pose = scene.outcome === "covered" && shown("verdict") ? "happy" : scene.pose;
  const clauses = useMemo(() => orderClauses(scene.clauses), [scene.clauses]);
  const reason = decidingClause(scene);
  const mainClause = clauses.find((c) => !isDefinition(c)) ?? clauses[0];
  const advocateQuote = dispute ? decidingQuote(dispute.advocate, scene.clauses) : null;
  const insurerQuote = dispute ? decidingQuote(dispute.insurer, scene.clauses) : null;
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
            {debate && (
              <>
                <g transform={`translate(330 ${GROUND_Y}) scale(1.3)`}><Advocate pose={advocatePose} /></g>
                <g transform={`translate(1270 ${GROUND_Y}) scale(1.3)`}><Insurer pose={insurerPose} /></g>
                {scene.outcome === "disputed" && (
                  <g transform={`translate(800 ${GROUND_Y - 69}) scale(1.5)`}><Scale tilt={tilt} /></g>
                )}
              </>
            )}
            {checker && (
              <motion.g initial={reduced ? { x: 0 } : { x: 500 }} animate={{ x: 0 }} transition={{ duration: 0.6 }}>
                <g transform={`translate(${debate ? 1010 : 1290} ${GROUND_Y}) scale(${debate ? 1.1 : 1.3})`}><Checker state={checker} /></g>
              </motion.g>
            )}
          </svg>

          <p className="absolute left-4 top-4 rounded-full border border-line bg-paper/90 px-3 py-1 text-sm font-semibold uppercase tracking-[0.2em] text-gold">
            {scene.setting}
          </p>

          <AnimatePresence>
            {(shown("verdict") || shown("outcome_label")) && (
              <motion.div key="verdict" className="absolute right-4 top-12 flex sm:top-4 origin-top-right scale-75 flex-col items-end sm:scale-100"
                initial={{ opacity: 0, scale: 0.6 }} animate={{ opacity: 1, scale: 1 }} transition={{ type: "spring", bounce: 0.4 }}>
                <VerdictCallout outcome={scene.outcome} label={scene.label} />
                {reason && (
                  <p className="mt-2 hidden rounded-[12px] border border-line bg-paper px-3 py-2 text-sm text-ink sm:block">
                    “{shortQuote(reason.quote, 48)}” <span className="font-semibold text-gold">· {clauseTitle(reason)}</span>
                  </p>
                )}
              </motion.div>
            )}
          </AnimatePresence>

          {scene.outcome === "disputed" && dispute && (
            <>
              <Reveal when={shown("advocate_argues")} className="absolute left-4 top-[22%] hidden sm:block">
                <SpeechBubble who="Advocate" text={dispute.advocate_bubble} tail="left"
                  source={advocateQuote ? clauseTitle(advocateQuote) : undefined} />
              </Reveal>
              <Reveal when={shown("insurer_argues")} className="absolute right-4 top-[22%] hidden sm:block">
                <SpeechBubble who="Insurer" text={dispute.insurer_bubble} tail="right"
                  source={insurerQuote ? clauseTitle(insurerQuote) : undefined} />
              </Reveal>
            </>
          )}

          {checker && <CheckerNote state={checker} rejected={rejectionText(scene.citation_fixes[0])} verified={verified} centred={debate}
            retrying={shown("lawyer_retries") && !shown("citation_accepted")} placement="stage" />}
        </div>
        {checker && <CheckerNote state={checker} rejected={rejectionText(scene.citation_fixes[0])} verified={verified} centred={debate}
          retrying={shown("lawyer_retries") && !shown("citation_accepted")} placement="below" />}

        <motion.p initial={false} animate={{ opacity: captionShown ? 1 : 0, y: captionShown ? 0 : 16 }}
          transition={{ duration: 0.3 }} aria-hidden={!captionShown}
          className="border-t border-line px-4 py-3 text-center font-display text-[28px] leading-tight tracking-wide text-ink sm:text-[40px]">
          {scene.caption}
        </motion.p>
      </div>

      <div className="mt-4 space-y-3">
        <Reveal when={!!reason && shown("verdict")} className="sm:hidden">
          {reason && (
            <p className="rounded-[12px] border border-line bg-panel px-3 py-2 text-sm text-ink">
              “{shortQuote(reason.quote, 80)}” <span className="font-semibold text-gold">· {clauseTitle(reason)}</span>
            </p>
          )}
        </Reveal>
        {scene.outcome === "disputed" ? (
          <div className="grid gap-3 sm:grid-cols-2">
            <Reveal when={shown("advocate_argues") && !!advocateQuote}>
              {advocateQuote && <PolicyQuote clause={advocateQuote} who="Advocate relies on" said={dispute?.advocate_bubble} tone="border-primary" link={pdfLink(advocateQuote.page)} />}
            </Reveal>
            <Reveal when={shown("insurer_argues") && !!insurerQuote}>
              {insurerQuote && <PolicyQuote clause={insurerQuote} who="Insurer relies on" said={dispute?.insurer_bubble} tone="border-notcovered/70" link={pdfLink(insurerQuote.page)} />}
            </Reveal>
          </div>
        ) : (
          <Reveal when={shown("clause_highlight") && mainClause !== undefined}>
            {mainClause && <PolicyQuote clause={mainClause} link={pdfLink(mainClause.page)} />}
          </Reveal>
        )}
        <Reveal when={hasMoney && (shown("money") || shown("reason") || (debate && shown("outcome_label")))}>
          <MoneyBar scene={scene} />
        </Reveal>
        <Reveal when={scene.outcome === "incomplete" && shown("reason")}>
          <p className="text-base text-muted">The other scenes still play.</p>
        </Reveal>
        <Reveal when={shown("depends_question") && !!scene.depends_on}>
          <DependsCard question={scene.depends_on ?? ""} ifYes={scene.if_yes} />
        </Reveal>
        <Reveal when={shown("insurer_question") && !!dispute}>
          {dispute && <QuestionCard question={dispute.insurer_question} dependsOn={disputeDependsOn} />}
        </Reveal>
        <Reveal when={shown("clause_chip")}>
          <div className="flex flex-wrap gap-2">
            {clauses.map((clause) => (
              <ClauseChip key={clause.id} title={clauseTitle(clause)} section={isDefinition(clause) ? undefined : clause.section}
                page={clause.page} onOpen={onReadMore && (() => onReadMore(clause.id))} />
            ))}
          </div>
        </Reveal>
        <Reveal when={shown("do_now")}><DoNowCallout steps={scene.do_now} /></Reveal>
      </div>
    </div>
  );
}

/** What the checker is saying while it checks a citation. It never covers a character: from the sm
 * breakpoint it sits in the floor strip below the ground line, and on phones, where that strip is
 * too thin, it sits under the picture instead. */
function CheckerNote({ state, rejected, retrying, verified, centred, placement }: {
  state: CheckerState; rejected: string; retrying: boolean; verified: boolean; centred: boolean;
  placement: "stage" | "below";
}) {
  const text = verified ? "✓ Both quotes are in your policy" : retrying ? "↻ The lawyer tries again with a real clause…"
    : state === "reject" ? rejected : state === "accept" ? "✓ Found in your policy" : "Checking the quote…";
  const tone = retrying ? "border-gold text-gold" : state === "reject" ? "border-notcovered text-notcovered"
    : state === "accept" ? "border-covered text-covered" : "border-line text-ink";
  return (
    <motion.p key={text} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }}
      className={`rounded-[12px] border-2 bg-paper/90 px-3 py-2 text-sm font-semibold sm:text-base ${tone} ${
        placement === "below" ? "mx-auto my-2 w-fit sm:hidden"
          : `absolute bottom-3 hidden sm:block ${centred ? "inset-x-0 mx-auto w-fit" : "right-4"}`}`}>
      {text}
    </motion.p>
  );
}

/** The clause the debate is about, as a page from the policy with the quoted words highlighted. */
function PolicyQuote({ clause, who, said, tone = "border-line", link }: {
  clause: ClauseRef; who?: string; said?: string; tone?: string; link: PdfLink;
}) {
  return (
    <figure className={`h-full rounded-[16px] border bg-panel px-4 py-3 ${tone}`}>
      {who && <p className="text-sm font-semibold uppercase tracking-[0.2em] text-muted">{who}</p>}
      {said && <p className="mt-1 text-base font-semibold text-ink sm:hidden">“{said}”</p>}
      <figcaption className="text-sm text-muted">
        <span aria-hidden>📄</span> <span className="font-semibold text-gold">{clauseTitle(clause)}</span> · <PdfPage page={clause.page} link={link} />
      </figcaption>
      <blockquote className="mt-2 text-base text-ink">
        “<mark className="rounded-[4px] bg-gold/20 px-1 text-ink">{shortQuote(clause.quote, 160)}</mark>”
      </blockquote>
    </figure>
  );
}

function Reveal({ when, children, className }: { when: boolean; children: ReactNode; className?: string }) {
  return (
    <AnimatePresence initial={false}>
      {when && (
        <motion.div className={className} initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.3 }}>
          {children}
        </motion.div>
      )}
    </AnimatePresence>
  );
}
