import { poseFor } from "./ids";

/**
 * Kit characters. Each is drawn with its feet at (0, 0) and is about 280 units tall, so a scene
 * places it with a transform on the ground line.
 */

type Arms = "down" | "up" | "sling" | "point" | "shrug" | "hold";

const LIMB = { strokeLinecap: "round" as const, strokeWidth: 16 };

function ArmsPath({ arms, side }: { arms: Arms; side: -1 | 1 }) {
  // Shoulder at (±30, -185). Each pose is one polyline per arm.
  const sx = 30 * side;
  const shapes: Record<Arms, string> = {
    down: `M${sx} -185 L${sx + 14 * side} -120`,
    up: `M${sx} -185 L${sx + 40 * side} -250`,
    sling: side === -1 ? `M${sx} -185 L${sx + 6 * side} -150 L${sx + 40} -140` : `M${sx} -185 L${sx + 14 * side} -120`,
    point: side === 1 ? `M${sx} -185 L${sx + 70} -215` : `M${sx} -185 L${sx + 14 * side} -120`,
    shrug: `M${sx} -185 L${sx + 30 * side} -160 L${sx + 46 * side} -195`,
    hold: side === 1 ? `M${sx} -185 L${sx + 26} -140` : `M${sx} -185 L${sx + 14 * side} -120`,
  };
  return <path d={shapes[arms]} fill="none" {...LIMB} className="stroke-ink" />;
}

function Legs() {
  return (
    <g>
      <path d="M-14 -105 L-20 0" {...LIMB} strokeWidth={18} className="stroke-ink" />
      <path d="M14 -105 L20 0" {...LIMB} strokeWidth={18} className="stroke-ink" />
    </g>
  );
}

type Mood = "calm" | "sad" | "smile";

function Head({ mood, tilt = 0, hair = "fill-paper" }: { mood: Mood; tilt?: number; hair?: string }) {
  const mouth = { calm: "M-10 -222 h20", sad: "M-11 -218 q11 -10 22 0", smile: "M-12 -226 q12 12 24 0" }[mood];
  return (
    <g transform={`rotate(${tilt} 0 -236)`}>
      <circle cy={-236} r={32} className="fill-ink" />
      <path d="M-32 -244 q32 -40 64 0 q-32 -16 -64 0 z" className={hair} />
      <circle cx={-11} cy={-240} r={4} className="fill-paper" />
      <circle cx={11} cy={-240} r={4} className="fill-paper" />
      <path d={mouth} fill="none" strokeWidth={4} strokeLinecap="round" className="stroke-paper" />
    </g>
  );
}

/** The traveller: gold jacket, red backpack. */
export function Traveller({ pose }: { pose: string }) {
  const p = poseFor(pose);
  const arms: Arms = p === "happy" ? "up" : p === "hurt" ? "sling" : "down";
  return (
    <g aria-label={`Traveller, ${p}`}>
      <rect x={-52} y={-200} width={36} height={80} rx={10} className="fill-curtain" />
      <Legs />
      <rect x={-34} y={-205} width={68} height={108} rx={26} className="fill-gold" />
      <ArmsPath arms={arms} side={-1} />
      <ArmsPath arms={arms} side={1} />
      {p === "hurt" && (
        <>
          <path d="M-40 -168 q30 22 74 -6" fill="none" strokeWidth={10} className="stroke-ink/80" />
          <rect x={-8} y={-158} width={36} height={22} rx={6} className="fill-ink" />
        </>
      )}
      <Head mood={p === "hurt" ? "sad" : p === "happy" ? "smile" : "calm"} tilt={p === "hurt" ? -8 : 0} />
      {p === "hurt" && <path d="M40 -280 q8 14 0 22 q-8 -8 0 -22 z" className="fill-depends" />}
      {p === "happy" && (
        <g className="fill-gold">
          <path d="M-70 -280 l6 -14 l6 14 l14 6 l-14 6 l-6 14 l-6 -14 l-14 -6 z" />
          <path d="M70 -300 l4 -10 l4 10 l10 4 l-10 4 l-4 10 l-4 -10 l-10 -4 z" />
        </g>
      )}
    </g>
  );
}

export type LawyerPose = "standing" | "argue" | "shrug";

function Lawyer({ suit, accent, pose, prop }: { suit: string; accent: string; pose: LawyerPose; prop: "briefcase" | "clipboard" }) {
  const arms: Arms = pose === "argue" ? "point" : pose === "shrug" ? "shrug" : "hold";
  return (
    <g>
      <Legs />
      <rect x={-36} y={-205} width={72} height={112} rx={22} className={suit} />
      <path d="M0 -205 l-10 16 l10 50 l10 -50 z" className={accent} />
      <ArmsPath arms={arms} side={-1} />
      <ArmsPath arms={arms} side={1} />
      {pose === "standing" && prop === "briefcase" && (
        <g>
          <rect x={44} y={-132} width={56} height={40} rx={6} className="fill-panel stroke-ink" strokeWidth={4} />
          <path d="M60 -132 v-8 h24 v8" fill="none" strokeWidth={4} className="stroke-ink" />
        </g>
      )}
      {pose === "standing" && prop === "clipboard" && (
        <g>
          <rect x={44} y={-170} width={44} height={58} rx={4} className="fill-ink" />
          <path d="M52 -152 h28 M52 -140 h28 M52 -128 h18" strokeWidth={4} className="stroke-paper" />
        </g>
      )}
      <Head mood={pose === "shrug" ? "sad" : "calm"} hair="fill-muted" />
      {pose === "shrug" && <text x={0} y={-290} textAnchor="middle" className="fill-ink font-display" fontSize={44}>?</text>}
    </g>
  );
}

/** Argues for the traveller: blue suit, gold tie, briefcase. */
export const Advocate = ({ pose = "standing" }: { pose?: LawyerPose }) => (
  <g aria-label="Advocate"><Lawyer suit="fill-primary" accent="fill-gold" pose={pose} prop="briefcase" /></g>
);

/** Argues for the insurer: dark red suit, light tie, clipboard. */
export const Insurer = ({ pose = "standing" }: { pose?: LawyerPose }) => (
  <g aria-label="Insurer's lawyer"><Lawyer suit="fill-curtain stroke-ink/40" accent="fill-ink" pose={pose} prop="clipboard" /></g>
);

export type CheckerState = "idle" | "scan" | "reject" | "accept";

/**
 * The checker: the visual form of the Verifier, which is code, not an agent. A round,
 * robot-like inspector with a magnifying glass and a stamp for ✗ or ✓.
 */
export function Checker({ state = "idle" }: { state?: CheckerState }) {
  return (
    <g aria-label={`Checker, ${state}`}>
      <path d="M-14 -90 L-18 0 M14 -90 L18 0" {...LIMB} className="stroke-muted" />
      <rect x={-50} y={-190} width={100} height={110} rx={30} className="fill-muted" />
      <rect x={-36} y={-168} width={72} height={34} rx={14} className="fill-paper" />
      <circle cx={-14} cy={-151} r={6} className="fill-gold" />
      <circle cx={14} cy={-151} r={6} className="fill-gold" />
      <path d="M0 -190 v-26" strokeWidth={5} className="stroke-muted" />
      <circle cy={-220} r={8} className="fill-gold" />
      {/* Arm with the magnifier */}
      <path d="M48 -130 L86 -160" {...LIMB} strokeWidth={12} className="stroke-muted" />
      <g transform={state === "scan" ? "translate(-20 40)" : ""}>
        <circle cx={108} cy={-184} r={30} className="fill-ink/10 stroke-gold" strokeWidth={8} />
        <path d="M88 -162 L76 -148" strokeWidth={12} strokeLinecap="round" className="stroke-gold" />
      </g>
      {state === "reject" && (
        <g transform="translate(-100 -250)">
          <circle r={36} className="fill-notcovered" />
          <path d="M-14 -14 L14 14 M14 -14 L-14 14" strokeWidth={8} strokeLinecap="round" className="stroke-paper" />
        </g>
      )}
      {state === "accept" && (
        <g transform="translate(-100 -250)">
          <circle r={36} className="fill-covered" />
          <path d="M-16 0 L-4 12 L16 -12" fill="none" strokeWidth={8} strokeLinecap="round" className="stroke-paper" />
        </g>
      )}
    </g>
  );
}
