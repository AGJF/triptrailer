import { AnimatePresence, MotionConfig, motion } from "motion/react";
import { useEffect, useRef, useState } from "react";
import { Button, Card, ErrorBox, LabelBadges, Page, Title } from "../components/ui";
import { openEvents } from "../lib/api";
import { OUTCOME_STYLE } from "../lib/outcomes";
import { Prop } from "../scenes/kit/props";
import type { Outcome, RunEvent, RunLabels, RunResult, Stage } from "../lib/types";

/** Each step of the run as a day on a film set: a funny title, the real work, and set chatter. */
const STAGES: { id: Stage; icon: string; title: string; work: string; chatter: string[] }[] = [
  {
    id: "reader", icon: "receipt", title: "Learning the lines",
    work: "The Reader copies every clause of your policy word for word, then reads the plan tables.",
    chatter: [
      "Highlighting the fine print…", "Counting every “unless” and “except”…", "Squinting at the plan tables…",
      "Copying clauses word for word. No improvising…", "Finding where the excess is hiding…", "Double-checking the definitions…",
    ],
  },
  {
    id: "trip_parser", icon: "passport", title: "Casting the stars",
    work: "The Trip parser works out who's travelling, where, for how long, and what you'll do.",
    chatter: [
      "Calling your agent…", "Checking everyone's age…", "Packing the luggage…",
      "Booking the location shoot…", "Noting any health conditions you mentioned…", "Only casting add-ons you said you bought…",
    ],
  },
  {
    id: "scriptwriter", icon: "plane", title: "Writing the plot twists",
    work: "The Scriptwriter picks what's most likely to go wrong on this trip, with every deciding detail.",
    chatter: [
      "Brainstorming what could go wrong…", "Thinking about your destination…", "Adding a dramatic flight delay…",
      "Cutting the boring scenes…", "Ranking the twists by how likely they are…", "Making sure every detail is in the script…",
    ],
  },
  {
    id: "debates", icon: "scale", title: "Lights, camera… objection!",
    work: "Two AI lawyers argue every scene: one for you, one for the insurer. Both must quote your policy.",
    chatter: [
      "The advocate clears their throat…", "The insurer flips through the exclusions…", "“Objection! Quote the clause, please.”",
      "Both sides hunting for the exact words…", "The advocate looks for the kindest honest reading…", "The insurer looks for the strictest honest reading…",
    ],
  },
  {
    id: "verifier", icon: "magnifier", title: "Checking the stunts",
    work: "The Verifier (code, no AI) checks every quote exists in your policy and calculates the money.",
    chatter: [
      "Is every quoted clause real?…", "Matching each quote word for word…", "Doing the maths. No AI allowed…",
      "Taking off the excess first…", "Counting the time blocks…", "Flagging anything that doesn't add up…",
    ],
  },
  {
    id: "director", icon: "camera", title: "Final cut",
    work: "The Director turns each verified scene into a moment of your trailer.",
    chatter: [
      "Choosing the best angle…", "Picking the backgrounds…", "Trimming the captions to fit…",
      "Writing the questions for your insurer…", "Adding dramatic music (in your head)…", "Rolling the credits…",
    ],
  },
];

type Status = "waiting" | "running" | "done";
type LogLine = { kind: "info" | "take"; text: string };

type Props = {
  source: { runId: string } | { sample: true };
  labels: RunLabels;
  onDone: (result: RunResult) => void;
  onBack: () => void;
  onSample: () => void;
};

export function Processing({ source, labels, onDone, onBack, onSample }: Props) {
  const [status, setStatus] = useState<Record<Stage, Status>>(
    Object.fromEntries(STAGES.map((s) => [s.id, "waiting"])) as Record<Stage, Status>,
  );
  const [takes, setTakes] = useState<Partial<Record<Stage, number>>>({});
  const [debates, setDebates] = useState({ done: 0, total: 0 });
  const [verified, setVerified] = useState<{ id: string; outcome: Outcome }[]>([]);
  const [log, setLog] = useState<LogLine[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [reconnecting, setReconnecting] = useState(false);
  const [runLabels, setRunLabels] = useState(labels);
  const [wrapped, setWrapped] = useState(false);
  const finished = useRef(false);
  const seconds = useClock(!wrapped && !error);

  useEffect(() => {
    const handle = (event: RunEvent) => {
      if (event.mode === "replay") setRunLabels((l) => ({ ...l, mode: "replay" }));
      switch (event.type) {
        case "stage_started":
          setStatus((s) => ({ ...s, [event.stage!]: "running", ...(event.stage === "debates" ? { verifier: "running" } : {}) }));
          if (event.stage === "debates") setDebates({ done: 0, total: event.total ?? 0 });
          break;
        case "stage_done":
          setStatus((s) => ({ ...s, [event.stage!]: "done" }));
          if (event.stage === "scriptwriter" && event.scenarios)
            setLog((l) => [...l, { kind: "info", text: `🎞 Tonight's scenes: ${event.scenarios!.map((s) => s.title).join(" · ")}` }]);
          break;
        case "scene_verified":
          setDebates({ done: event.done ?? 0, total: event.total ?? 0 });
          setVerified((v) => [...v, { id: event.scenario_id!, outcome: event.outcome! }]);
          break;
        case "retry": {
          if (event.kind === "busy") {
            setLog((l) => [...l, { kind: "info", text: `⏳ ${event.message}` }]);
            break;
          }
          const stage = event.stage ?? "debates";
          setTakes((t) => ({ ...t, [stage]: (t[stage] ?? 1) + 1 }));
          const reason = event.problems ? ` (${event.problems[0]})` : "";
          setLog((l) => [...l, { kind: "take", text: `🎬 Cut! New take: ${event.message}${reason}` }]);
          break;
        }
        case "done":
          finished.current = true;
          setWrapped(true);
          setTimeout(() => onDone(event.result!), 1400);
          break;
        case "error":
          finished.current = true;
          setError(event.message ?? "Something went wrong.");
          break;
      }
    };
    return openEvents(source, handle, (state) => !finished.current && setReconnecting(state === "reconnecting"));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const statuses = STAGES.map((s) => status[s.id]);
  const runningIndex = statuses.lastIndexOf("running");
  const firstWaiting = statuses.indexOf("waiting");
  const currentIndex = runningIndex >= 0 ? runningIndex : firstWaiting >= 0 ? firstWaiting : STAGES.length - 1;
  const current = STAGES[currentIndex];
  const minutes = Math.floor(seconds / 60);

  return (
    <MotionConfig reducedMotion="user">
      <Page>
        <div className="flex flex-wrap items-end justify-between gap-3">
          <Title kicker="Now filming">Making your trailer</Title>
          <div className="flex flex-col items-end gap-2">
            <LabelBadges labels={runLabels} />
            <p className="text-sm text-muted">
              ⏱ Time on set {minutes}:{String(seconds % 60).padStart(2, "0")}
            </p>
          </div>
        </div>

        <AnimatePresence>
          {reconnecting && (
            <motion.p
              initial={{ opacity: 0, height: 0 }}
              animate={{ opacity: 1, height: "auto" }}
              exit={{ opacity: 0, height: 0 }}
              role="status"
              className="mt-4 rounded-[12px] bg-amber/10 px-4 py-3 text-base"
            >
              📡 Connection lost, reconnecting… Nothing is lost: we'll pick up where we left off.
            </motion.p>
          )}
        </AnimatePresence>

        <Card className="mt-6 overflow-hidden">
          <AnimatePresence mode="wait">
            {wrapped ? (
              <motion.div key="wrap" initial={{ opacity: 0, scale: 0.95 }} animate={{ opacity: 1, scale: 1 }} className="py-6 text-center">
                <p className="text-[56px]" aria-hidden>
                  🎉
                </p>
                <p className="font-display text-[56px] leading-none tracking-wide text-gold">That's a wrap!</p>
                <p className="mt-2 text-base text-muted">Rolling your trailer…</p>
              </motion.div>
            ) : (
              <motion.div
                key={current.id}
                initial={{ opacity: 0, x: 32 }}
                animate={{ opacity: 1, x: 0 }}
                exit={{ opacity: 0, x: -32 }}
                transition={{ duration: 0.3 }}
              >
                <div className="flex flex-col gap-6 sm:flex-row sm:items-center">
                  <Clapperboard scene={currentIndex + 1} take={takes[current.id] ?? 1} />
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-4">
                      <svg viewBox="-80 -80 160 160" className="h-12 w-12 shrink-0 sm:h-16 sm:w-16" aria-hidden>
                        <Prop id={current.icon} />
                      </svg>
                      <p className="min-w-0 font-display text-[40px] leading-[1.1] tracking-wide sm:text-[52px]">{current.title}</p>
                    </div>
                    <p className="mt-2 text-base text-muted">{current.work}</p>
                    {!error && <Chatter key={current.id} lines={current.chatter} />}
                  </div>
                </div>
                {(current.id === "debates" || current.id === "verifier") && debates.total > 0 && (
                  <DebateProgress debates={debates} verified={verified} />
                )}
              </motion.div>
            )}
          </AnimatePresence>
        </Card>

        <Card className="mt-4">
          <h2 className="text-sm font-semibold uppercase tracking-[0.25em] text-gold">Shot list</h2>
          <ol className="mt-4 grid gap-3 sm:grid-cols-2">
            {STAGES.map((stage, i) => {
              const s = wrapped ? "done" : status[stage.id];
              return (
                <li key={stage.id} className="flex items-center gap-3">
                  <StatusDot status={s} />
                  <span className={`text-base ${s === "waiting" ? "text-muted" : "text-ink"}`}>
                    <span className="text-sm text-muted">Scene {i + 1} · </span>
                    {stage.title}
                    {(takes[stage.id] ?? 1) > 1 && <span className="text-sm text-gold"> · take {takes[stage.id]}</span>}
                  </span>
                </li>
              );
            })}
          </ol>
        </Card>

        {log.length > 0 && (
          <Card className="mt-4">
            <h2 className="text-sm font-semibold uppercase tracking-[0.25em] text-gold">Behind the scenes</h2>
            <ul className="mt-3 space-y-2">
              {log.map((line, i) => (
                <motion.li
                  key={i}
                  initial={{ opacity: 0, x: -8 }}
                  animate={{ opacity: 1, x: 0 }}
                  className={`rounded-[12px] px-3 py-2 text-sm ${line.kind === "take" ? "bg-amber/10 text-ink" : "text-muted"}`}
                >
                  {line.text}
                </motion.li>
              ))}
            </ul>
          </Card>
        )}

        {error && (
          <ErrorBox message={error}>
            <Button variant="secondary" onClick={onBack}>
              Try again
            </Button>
            <Button onClick={onSample}>▶ Watch the sample</Button>
          </ErrorBox>
        )}
      </Page>
    </MotionConfig>
  );
}

/** Rotates through a step's set chatter, one line every few seconds. */
function Chatter({ lines }: { lines: string[] }) {
  const [index, setIndex] = useState(0);
  useEffect(() => {
    const timer = setInterval(() => setIndex((i) => (i + 1) % lines.length), 2600);
    return () => clearInterval(timer);
  }, [lines]);
  return (
    <div className="mt-4 min-h-12" aria-live="polite">
      <AnimatePresence mode="wait">
        <motion.p
          key={index}
          initial={{ opacity: 0, y: 16 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0, y: -16 }}
          transition={{ duration: 0.3 }}
          className="pb-1 text-xl italic leading-normal text-gold"
        >
          {lines[index]}
        </motion.p>
      </AnimatePresence>
    </div>
  );
}

/** A clapperboard whose clapper snaps shut on every new scene or take. */
function Clapperboard({ scene, take }: { scene: number; take: number }) {
  const stripes = "repeating-linear-gradient(-45deg, var(--color-ink) 0 12px, var(--color-paper) 12px 24px)";
  return (
    <div className="w-48 shrink-0 select-none" role="img" aria-label={`Scene ${scene}, take ${take}`}>
      <motion.div
        key={`${scene}-${take}`}
        className="h-8 origin-bottom-left rounded-t-[4px]"
        style={{ background: stripes }}
        initial={{ rotate: -24 }}
        animate={{ rotate: [-24, -24, 0, -4, 0] }}
        transition={{ duration: 0.7, times: [0, 0.3, 0.6, 0.8, 1] }}
      />
      <div className="h-3" style={{ background: stripes }} />
      <div className="rounded-b-[8px] bg-paper p-3 ring-1 ring-line">
        <p className="text-sm uppercase tracking-[0.2em] text-muted">TripTrailer</p>
        <div className="mt-1 flex justify-between font-display text-[28px] leading-none">
          <span>Scene {scene}</span>
          <span className="text-gold">Take {take}</span>
        </div>
      </div>
    </div>
  );
}

function DebateProgress({ debates, verified }: { debates: { done: number; total: number }; verified: { id: string; outcome: Outcome }[] }) {
  return (
    <div className="mt-6">
      <div className="flex justify-between text-sm text-muted">
        <span>Scenes argued and fact-checked</span>
        <span>
          {debates.done} of {debates.total}
        </span>
      </div>
      <div className="mt-1 h-2 overflow-hidden rounded-full bg-line">
        <motion.div
          className="h-full rounded-full bg-gold"
          animate={{ width: `${(debates.done / debates.total) * 100}%` }}
          transition={{ duration: 0.6 }}
        />
      </div>
      <div className="mt-3 flex flex-wrap gap-2">
        {verified.map((v) => (
          <motion.span
            key={v.id}
            initial={{ scale: 0.6, opacity: 0 }}
            animate={{ scale: 1, opacity: 1 }}
            className={`rounded-full px-3 py-1 text-sm font-semibold ${OUTCOME_STYLE[v.outcome].chip}`}
          >
            {OUTCOME_STYLE[v.outcome].icon} {OUTCOME_STYLE[v.outcome].label}
          </motion.span>
        ))}
      </div>
    </div>
  );
}

function StatusDot({ status }: { status: Status }) {
  if (status === "done")
    return (
      <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-covered text-sm font-bold text-paper" aria-label="Done">
        ✓
      </span>
    );
  if (status === "running")
    return (
      <span className="relative flex h-6 w-6 shrink-0 items-center justify-center" aria-label="Filming">
        <motion.span
          className="absolute inset-0 rounded-full bg-notcovered/30"
          animate={{ scale: [1, 1.5, 1] }}
          transition={{ repeat: Infinity, duration: 1.2 }}
        />
        <span className="h-3 w-3 rounded-full bg-notcovered" />
      </span>
    );
  return <span className="h-6 w-6 shrink-0 rounded-full border-2 border-line" aria-label="Waiting" />;
}

/** Seconds since the screen opened; stops counting when `running` turns false. */
function useClock(running: boolean) {
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    if (!running) return;
    const timer = setInterval(() => setSeconds((s) => s + 1), 1000);
    return () => clearInterval(timer);
  }, [running]);
  return seconds;
}
