import type { ReactElement } from "react";

/** Kit props, each centred on (0, 0) and about 100 units wide. */

const Suitcase = () => (
  <g>
    <path d="M-16 -46 v-12 h32 v12" fill="none" strokeWidth={6} className="stroke-ink" />
    <rect x={-40} y={-46} width={80} height={90} rx={10} className="fill-curtain stroke-ink/40" strokeWidth={3} />
    <path d="M-20 -46 v90 M20 -46 v90" strokeWidth={6} className="stroke-gold/80" />
    <circle cx={-26} cy={48} r={6} className="fill-ink" />
    <circle cx={26} cy={48} r={6} className="fill-ink" />
  </g>
);

const Plane = () => (
  <g transform="rotate(-12)">
    <path d="M-56 0 q0 -10 14 -10 h82 q16 0 16 10 q0 10 -16 10 h-82 q-14 0 -14 -10 z" className="fill-ink" />
    <path d="M-4 -8 L-22 -46 h14 L22 -8 z M-4 8 L-22 46 h14 L22 8 z" className="fill-ink/80" />
    <path d="M-50 -6 L-62 -28 h10 L-36 -8 z" className="fill-ink/80" />
    <path d="M38 -4 h10 v-2 h-10 z" className="fill-primary" />
  </g>
);

const Phone = () => (
  <g>
    <rect x={-28} y={-50} width={56} height={100} rx={10} className="fill-ink" />
    <rect x={-22} y={-40} width={44} height={74} rx={4} className="fill-primary/60" />
    <circle cy={42} r={4} className="fill-paper" />
  </g>
);

const Camera = () => (
  <g>
    <rect x={-48} y={-28} width={96} height={64} rx={10} className="fill-ink" />
    <rect x={-24} y={-40} width={30} height={14} rx={3} className="fill-ink" />
    <circle cy={4} r={22} className="fill-paper" />
    <circle cy={4} r={13} className="fill-primary/70" />
    <circle cx={34} cy={-16} r={5} className="fill-gold" />
  </g>
);

const Receipt = () => (
  <g>
    <path d="M-32 -50 h64 v92 l-8 8 l-8 -8 l-8 8 l-8 -8 l-8 8 l-8 -8 l-8 8 l-8 -8 z" className="fill-ink" />
    <path d="M-20 -34 h40 M-20 -20 h30 M-20 -6 h40 M-20 8 h22" strokeWidth={5} className="stroke-muted" />
    <path d="M-20 26 h40" strokeWidth={6} className="stroke-gold" />
  </g>
);

const Passport = () => (
  <g>
    <rect x={-34} y={-46} width={68} height={92} rx={6} className="fill-curtain stroke-ink/40" strokeWidth={3} />
    <circle cy={-6} r={18} fill="none" strokeWidth={4} className="stroke-gold" />
    <path d="M-18 -6 h36 M0 -24 q-10 18 0 36 q10 -18 0 -36" fill="none" strokeWidth={3} className="stroke-gold" />
    <path d="M-16 28 h32" strokeWidth={4} className="stroke-gold" />
  </g>
);

const Snowboard = () => (
  <g transform="rotate(-20)">
    <rect x={-60} y={-14} width={120} height={28} rx={14} className="fill-primary" />
    <path d="M-40 -14 v28 M40 -14 v28" strokeWidth={4} className="stroke-gold" />
    <rect x={-30} y={-8} width={16} height={16} rx={3} className="fill-ink" />
    <rect x={14} y={-8} width={16} height={16} rx={3} className="fill-ink" />
  </g>
);

const Car = () => (
  <g>
    <path d="M-58 14 v-18 q0 -10 10 -12 l16 -22 q4 -6 12 -6 h40 q8 0 12 6 l16 22 q10 2 10 12 v18 z" className="fill-primary" />
    <path d="M-26 -16 l10 -16 h18 v16 z M8 -16 v-16 h16 l10 16 z" className="fill-paper/70" />
    <circle cx={-32} cy={16} r={13} className="fill-ink" />
    <circle cx={32} cy={16} r={13} className="fill-ink" />
    <circle cx={-32} cy={16} r={5} className="fill-muted" />
    <circle cx={32} cy={16} r={5} className="fill-muted" />
  </g>
);

const Magnifier = () => (
  <g>
    <circle cx={-10} cy={-10} r={30} className="fill-ink/10 stroke-gold" strokeWidth={8} />
    <path d="M12 12 L40 40" strokeWidth={12} strokeLinecap="round" className="stroke-gold" />
  </g>
);

/** The scale of justice. `tilt` is -1 (tips to the advocate, left), 0 (level) or 1 (tips right). */
export const Scale = ({ tilt = 0 }: { tilt?: number }) => (
  <g>
    <path d="M0 -50 v96 M-26 46 h52" strokeWidth={6} strokeLinecap="round" className="stroke-gold" />
    <circle cy={-52} r={6} className="fill-gold" />
    <g transform={`rotate(${tilt * -14} 0 -50)`}>
      <path d="M-56 -50 h112" strokeWidth={6} strokeLinecap="round" className="stroke-gold" />
      <g transform="translate(-56 -50)">
        <path d="M0 0 L-16 34 M0 0 L16 34" strokeWidth={2} className="stroke-gold" />
        <path d="M-22 34 h44 q-4 12 -22 12 q-18 0 -22 -12 z" className="fill-gold" />
      </g>
      <g transform="translate(56 -50)">
        <path d="M0 0 L-16 34 M0 0 L16 34" strokeWidth={2} className="stroke-gold" />
        <path d="M-22 34 h44 q-4 12 -22 12 q-18 0 -22 -12 z" className="fill-gold" />
      </g>
    </g>
  </g>
);

const DRAWN: Record<string, () => ReactElement> = {
  suitcase: Suitcase, plane: Plane, phone: Phone, camera: Camera, receipt: Receipt,
  passport: Passport, snowboard: Snowboard, car: Car, magnifier: Magnifier, scale: () => <Scale />,
};

/** Draws a prop by id; an unknown id draws nothing rather than crashing the scene. */
export function Prop({ id }: { id: string }) {
  const Drawn = DRAWN[id];
  return Drawn ? <Drawn /> : null;
}
