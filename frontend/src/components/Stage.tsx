import { motion, useReducedMotion } from "motion/react";
import type { ReactNode } from "react";

/** Fixed pseudo-random dust specks (same on every render) floating in the projector beam. */
const DUST = Array.from({ length: 36 }, (_, i) => {
  const r = (n: number) => ((Math.sin(i * 12.9898 + n * 78.233) * 43758.5453) % 1 + 1) % 1;
  return { left: 20 + r(1) * 60, top: 2 + r(2) * 55, size: 1 + r(3) * 2.5, delay: r(4) * 6, drift: 15 + r(5) * 35 };
});

/**
 * A cinema seen from your seat: the projector beam comes from the booth behind you (wide near you,
 * narrowing onto the screen), dust floats in it, velvet curtains open, and rows of seats sit in
 * silhouette at the bottom, lit by the screen.
 */
export function Stage({ children }: { children: ReactNode }) {
  const still = useReducedMotion();
  return (
    <div className="relative isolate overflow-hidden">
      {/* Projector beam: from the top edge (behind you) converging onto the screen */}
      <motion.div
        aria-hidden
        className="pointer-events-none absolute inset-x-0 top-0 -z-10 h-[78%]"
        style={{
          clipPath: "polygon(30% 0, 70% 0, 62% 100%, 38% 100%)",
          background: "linear-gradient(to bottom, rgb(255 236 196 / 0.16), rgb(255 236 196 / 0.05) 70%, transparent)",
          filter: "blur(14px)",
        }}
        initial={{ opacity: 0 }}
        animate={still ? { opacity: 1 } : { opacity: [0, 1, 0.8, 1, 0.9, 1] }}
        transition={still ? { duration: 0 } : { delay: 1.4, duration: 2.2, times: [0, 0.3, 0.45, 0.6, 0.8, 1] }}
      />
      {/* Dust in the beam */}
      {!still &&
        DUST.map((d, i) => (
          <motion.span
            key={i}
            aria-hidden
            className="pointer-events-none absolute -z-10 rounded-full bg-[rgb(255_240_210)]"
            style={{ left: `${d.left}%`, top: `${d.top}%`, width: d.size, height: d.size }}
            animate={{ y: [0, d.drift, 0], x: [0, d.drift / 3, 0], opacity: [0, 0.6, 0] }}
            transition={{ delay: 1.8 + d.delay, duration: 7 + d.delay, repeat: Infinity, ease: "easeInOut" }}
          />
        ))}

      {children}

      <Seats />
      <Curtain side="left" still={!!still} />
      <Curtain side="right" still={!!still} />
    </div>
  );
}

const VIEW_W = 1440;
const VIEW_H = 230;

/** One empty cinema seat: padded backrest with a seam, the cushion's front edge, and armrests. */
function Seat({ x, y, w, h }: { x: number; y: number; w: number; h: number }) {
  const r = w * 0.28;
  const arm = w * 0.09;
  return (
    <g transform={`translate(${x} ${y})`}>
      <rect x={-arm * 0.6} y={h * 0.55} width={arm} height={h * 0.45} rx={arm / 2} />
      <rect x={w - arm * 0.4} y={h * 0.55} width={arm} height={h * 0.45} rx={arm / 2} />
      <path d={`M0 ${r} Q0 0 ${r} 0 L${w - r} 0 Q${w} 0 ${w} ${r} L${w} ${h * 0.8} L0 ${h * 0.8} Z`} />
      <line x1={w / 2} y1={h * 0.12} x2={w / 2} y2={h * 0.7} strokeOpacity={0.5} />
      <rect x={w * 0.04} y={h * 0.78} width={w * 0.92} height={h * 0.22} rx={h * 0.06} />
    </g>
  );
}

/** A row of seats drawn fully inside the view box, centred. */
function Row({ y, w, h, gap }: { y: number; w: number; h: number; gap: number }) {
  const count = Math.floor((VIEW_W + gap) / (w + gap));
  const start = (VIEW_W - (count * w + (count - 1) * gap)) / 2;
  return (
    <>
      {Array.from({ length: count }, (_, i) => (
        <Seat key={i} x={start + i * (w + gap)} y={y} w={w} h={h} />
      ))}
    </>
  );
}

/** Two rows of empty seats in front of you, their tops catching the screen's glow. */
function Seats() {
  return (
    <div aria-hidden className="pointer-events-none relative z-40 -mt-12 hidden sm:block">
      <div className="absolute inset-x-0 -top-6 h-20 bg-[radial-gradient(ellipse_at_top,rgb(160_190_255/0.10),transparent_70%)]" />
      <svg viewBox={`0 0 ${VIEW_W} ${VIEW_H}`} preserveAspectRatio="xMidYMax meet" className="relative block w-full">
        <g fill="#0a0d14" stroke="rgb(160 190 255 / 0.16)" strokeWidth="1.5">
          <Row y={14} w={82} h={92} gap={26} />
        </g>
        <g fill="#05070b" stroke="rgb(160 190 255 / 0.12)" strokeWidth="1.5">
          <Row y={104} w={104} h={118} gap={30} />
        </g>
      </svg>
    </div>
  );
}

/** One velvet curtain: closed over the screen at first, then swept aside, leaving its edge visible. */
function Curtain({ side, still }: { side: "left" | "right"; still: boolean }) {
  const open = side === "left" ? "-86%" : "86%";
  return (
    <motion.div
      aria-hidden
      className={`pointer-events-none absolute top-0 bottom-0 z-30 w-1/2 ${side === "left" ? "left-0" : "right-0"}`}
      style={{
        background:
          "repeating-linear-gradient(90deg, rgb(0 0 0 / 0.35) 0px, rgb(255 255 255 / 0.05) 22px, rgb(0 0 0 / 0.35) 44px), linear-gradient(to bottom, var(--color-curtain), rgb(30 4 9))",
        boxShadow: side === "left" ? "inset -30px 0 40px rgb(0 0 0 / 0.6)" : "inset 30px 0 40px rgb(0 0 0 / 0.6)",
      }}
      initial={{ x: still ? open : "0%" }}
      animate={{ x: open }}
      transition={{ delay: 0.4, duration: 1.8, ease: [0.65, 0, 0.35, 1] }}
    />
  );
}
