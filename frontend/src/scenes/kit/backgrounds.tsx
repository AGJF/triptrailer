import { useId } from "react";
import { backgroundKind, GROUND_Y, SCENE_H, SCENE_W } from "./ids";

/** Fixed pseudo-random numbers so the stars and windows are the same on every render. */
const rand = (i: number, n: number) => ((Math.sin(i * 12.9898 + n * 78.233) * 43758.5453) % 1 + 1) % 1;

const STARS = Array.from({ length: 40 }, (_, i) => ({ x: rand(i, 1) * SCENE_W, y: rand(i, 2) * 380, r: 1 + rand(i, 3) * 2 }));

const FAR = [
  [0, 180], [130, 240], [230, 150], [330, 290], [450, 200], [560, 260], [680, 170], [790, 310],
  [920, 220], [1040, 270], [1160, 190], [1270, 250], [1390, 300], [1500, 210],
] as const;

const NEAR = [
  [40, 260, 140], [220, 340, 120], [380, 220, 160], [600, 300, 110], [760, 380, 150],
  [960, 250, 130], [1140, 330, 170], [1350, 280, 140],
] as const;

/** Outdoors at dusk: sky, moon, stars and a city skyline. Used for streets, airports, slopes and beaches. */
export function Outdoor() {
  const sky = useId();
  return (
    <g>
      <defs>
        <linearGradient id={sky} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" style={{ stopColor: "var(--color-paper)" }} />
          <stop offset="1" style={{ stopColor: "var(--color-panel)" }} />
        </linearGradient>
      </defs>
      <rect width={SCENE_W} height={SCENE_H} fill={`url(#${sky})`} />
      {STARS.map((s, i) => (
        <circle key={i} cx={s.x} cy={s.y} r={s.r} className="fill-ink/50" />
      ))}
      <circle cx={1300} cy={170} r={110} className="fill-gold/5" />
      <circle cx={1300} cy={170} r={80} className="fill-gold/10" />
      <circle cx={1300} cy={170} r={56} className="fill-gold/90" />
      {FAR.map(([x, h], i) => (
        <rect key={i} x={x} y={GROUND_Y - h} width={120} height={h} className="fill-line/60" />
      ))}
      {NEAR.map(([x, h, w], i) => (
        <g key={i}>
          <rect x={x} y={GROUND_Y - h} width={w} height={h} className="fill-panel stroke-line" strokeWidth={2} />
          {Array.from({ length: Math.floor(h / 48) * 3 }, (_, j) => {
            const col = j % 3;
            const row = Math.floor(j / 3);
            return rand(i * 31 + j, 4) > 0.55 ? (
              <rect key={j} x={x + 16 + col * ((w - 44) / 2)} y={GROUND_Y - h + 20 + row * 48} width={12} height={18}
                className="fill-gold/50" />
            ) : null;
          })}
        </g>
      ))}
      <rect y={GROUND_Y} width={SCENE_W} height={SCENE_H - GROUND_Y} className="fill-paper" />
      <line x1={0} x2={SCENE_W} y1={GROUND_Y} y2={GROUND_Y} className="stroke-line" strokeWidth={3} />
    </g>
  );
}

/** Indoors at night: a wall, a moonlit window, a framed picture and a door. Used for hospitals, hotels and homes. */
export function Indoor() {
  const glow = useId();
  return (
    <g>
      <defs>
        <radialGradient id={glow} cx="0.5" cy="0.35" r="0.7">
          <stop offset="0" style={{ stopColor: "var(--color-line)" }} />
          <stop offset="1" style={{ stopColor: "var(--color-paper)" }} />
        </radialGradient>
      </defs>
      <rect width={SCENE_W} height={GROUND_Y} fill={`url(#${glow})`} />
      <rect y={GROUND_Y - 60} width={SCENE_W} height={60} className="fill-panel" />
      <line x1={0} x2={SCENE_W} y1={GROUND_Y - 60} y2={GROUND_Y - 60} className="stroke-line" strokeWidth={3} />

      {/* Window with the moon */}
      <rect x={1080} y={150} width={300} height={360} rx={8} className="fill-paper stroke-line" strokeWidth={10} />
      <circle cx={1290} cy={240} r={38} className="fill-gold/90" />
      <line x1={1230} x2={1230} y1={150} y2={510} className="stroke-line" strokeWidth={8} />
      <line x1={1080} x2={1380} y1={330} y2={330} className="stroke-line" strokeWidth={8} />
      <path d="M1060 140 h340 v24 h-340 z" className="fill-curtain" />
      <path d="M1060 164 q40 200 10 380 h-30 v-380 z M1400 164 q-40 200 -10 380 h30 v-380 z" className="fill-curtain/80" />

      {/* Picture frame */}
      <rect x={260} y={200} width={220} height={160} className="fill-panel stroke-gold/60" strokeWidth={8} />
      <path d="M280 340 l60 -70 l40 40 l30 -30 l50 60 z" className="fill-line" />

      {/* Door */}
      <rect x={620} y={250} width={190} height={410} className="fill-panel stroke-line" strokeWidth={6} />
      <circle cx={785} cy={470} r={9} className="fill-gold/70" />

      <rect y={GROUND_Y} width={SCENE_W} height={SCENE_H - GROUND_Y} className="fill-panel" />
      {Array.from({ length: 9 }, (_, i) => (
        <line key={i} x1={i * 200} x2={i * 200 - 120} y1={GROUND_Y} y2={SCENE_H} className="stroke-line" strokeWidth={2} />
      ))}
      <line x1={0} x2={SCENE_W} y1={GROUND_Y} y2={GROUND_Y} className="stroke-line" strokeWidth={3} />
    </g>
  );
}

export function Background({ id }: { id: string }) {
  return backgroundKind(id) === "indoor" ? <Indoor /> : <Outdoor />;
}
