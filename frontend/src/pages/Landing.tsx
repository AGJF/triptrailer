import { AnimatePresence, motion } from "motion/react";
import { useEffect, useState } from "react";
import { Stage } from "../components/Stage";
import { Button, NOT_ADVICE } from "../components/ui";
import { OUTCOME_STYLE } from "../lib/outcomes";
import type { Outcome } from "../lib/types";
import { Prop } from "../scenes/kit/props";

type Props = {
  live: boolean | null;
  sample: boolean | null;
  onStart: () => void;
  onSample: () => void;
};

const CUTS: { outcome: Outcome; prop: string; setting: string; caption: string; money: string }[] = [
  { outcome: "partial", prop: "plane", setting: "Day 1 · Changi", caption: "Your flight is delayed 9 hours", money: "Insurer pays S$100 of S$150" },
  { outcome: "covered", prop: "snowboard", setting: "Day 3 · Niseko", caption: "You twist your knee on the slopes", money: "Insurer pays S$1,400 · you pay the S$100 excess" },
  { outcome: "not_covered", prop: "phone", setting: "Day 5 · Sapporo", caption: "Your phone is taken from the table", money: "Left unattended: you pay S$1,200" },
  { outcome: "disputed", prop: "scale", setting: "Day 6 · Niseko", caption: "You ski between two marked runs", money: "The lawyers disagree: ask your insurer" },
];

const CREW = [
  { emoji: "📜", role: "Script supervisor", agent: "Reader", text: "Copies every clause of your policy, word for word." },
  { emoji: "✍️", role: "Screenwriter", agent: "Scriptwriter", text: "Writes the scenes most likely on your trip." },
  { emoji: "⚖️", role: "Two lawyers", agent: "Advocate vs Insurer", text: "Argue every scene from opposite sides, quoting the policy." },
  { emoji: "🔍", role: "Fact-checker", agent: "Verifier · code, no AI", text: "Checks every quote exists and calculates the money." },
  { emoji: "🎬", role: "Director", agent: "Director", text: "Turns each verified scene into a moment you can watch." },
];

export function Landing({ live, sample, onStart, onSample }: Props) {
  const play = sample ? onSample : onStart;
  return (
    <main className="overflow-hidden">
      <section className="relative pb-12">
        <Stage>
        <div className="relative mx-auto max-w-4xl px-4 pt-12 text-center sm:px-6 sm:pt-12">
          <motion.p
            initial={{ opacity: 0, letterSpacing: "0.6em" }}
            animate={{ opacity: 1, letterSpacing: "0.35em" }}
            transition={{ duration: 1.2 }}
            className="text-sm font-semibold uppercase text-gold"
          >
            A TripTrailer production
          </motion.p>
          <motion.h1
            initial={{ opacity: 0, scale: 1.08 }}
            animate={{ opacity: 1, scale: 1 }}
            transition={{ duration: 0.9, delay: 0.2 }}
            className="mt-4 font-display text-[56px] leading-[0.9] tracking-wide sm:text-[96px]"
          >
            What could go wrong
            <br />
            <span className="text-gold">on your trip?</span>
          </motion.h1>
          <motion.p
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            transition={{ duration: 1, delay: 0.8 }}
            className="mx-auto mt-6 max-w-xl text-xl italic text-muted"
          >
            One trip. Six things that could go wrong. One question: who pays?
          </motion.p>
        </div>

        <motion.div
          initial={{ opacity: 0, y: 40 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.8, delay: 0.5 }}
          className="relative mx-auto mt-12 max-w-4xl px-4 sm:px-6"
        >
          <Player onPlay={play} />
        </motion.div>
        </Stage>

        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ delay: 2 }}
          className="relative z-30 mt-6 flex flex-wrap justify-center gap-3 px-4 sm:-mt-6"
        >
          <Button onClick={onStart} disabled={live === false}>
            🎬 Make my own trailer
          </Button>
          <Button variant="secondary" onClick={onSample} disabled={sample === false}>
            ▶ Watch a sample trip
          </Button>
        </motion.div>
        {live === false && (
          <p role="status" className="relative mx-auto mt-6 max-w-md rounded-[12px] bg-amber/10 px-4 py-3 text-center text-base">
            Live mode needs an API key. Watch the recorded sample instead.
          </p>
        )}
        {sample === false && live !== false && (
          <p className="relative mt-4 text-center text-sm text-muted">The recorded sample isn't available yet.</p>
        )}
      </section>

      <section className="border-t border-white/5 px-4 py-12 sm:px-6">
        <div className="mx-auto max-w-5xl">
          <p className="text-center text-sm font-semibold uppercase tracking-[0.35em] text-gold">Starring</p>
          <h2 className="mt-2 text-center font-display text-[40px] tracking-wide sm:text-[56px]">The crew behind your trailer</h2>
          <div className="mt-12 grid gap-4 sm:grid-cols-5">
            {CREW.map((member, i) => (
              <motion.div
                key={member.role}
                initial={{ opacity: 0, y: 20 }}
                whileInView={{ opacity: 1, y: 0 }}
                viewport={{ once: true }}
                transition={{ delay: i * 0.08 }}
                className="rounded-[16px] border border-line bg-panel p-6"
              >
                <div className="text-[28px]" aria-hidden>{member.emoji}</div>
                <p className="mt-3 font-display text-[28px] leading-none tracking-wide">{member.role}</p>
                <p className="mt-1 text-sm font-semibold text-gold">{member.agent}</p>
                <p className="mt-3 text-sm text-muted">{member.text}</p>
              </motion.div>
            ))}
          </div>
          <div className="mx-auto mt-12 max-w-2xl text-center">
            <p className="text-xl text-ink">
              Every quote is checked against your policy. Every dollar is calculated by code, not guessed. When the
              wording is genuinely unclear, you see the debate, never a confident guess.
            </p>
            <p className="mt-6 text-sm text-muted">{NOT_ADVICE}</p>
          </div>
        </div>
      </section>
    </main>
  );
}

function Player({ onPlay }: { onPlay: () => void }) {
  const [cut, setCut] = useState(0);
  useEffect(() => {
    const timer = setInterval(() => setCut((c) => (c + 1) % CUTS.length), 3200);
    return () => clearInterval(timer);
  }, []);
  const scene = CUTS[cut];
  const style = OUTCOME_STYLE[scene.outcome];

  return (
    <div className="group relative aspect-video overflow-hidden rounded-[16px] border border-white/10 bg-black shadow-[var(--shadow-glow)]">
      <AnimatePresence mode="popLayout">
        <motion.div
          key={cut}
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          transition={{ duration: 0.8 }}
          className="absolute inset-0 bg-gradient-to-br from-panel via-paper to-black"
        >
          <motion.div
            initial={{ scale: 1.25 }}
            animate={{ scale: 1 }}
            transition={{ duration: 3.4, ease: "linear" }}
            className="absolute inset-0 flex items-center justify-center opacity-30"
            aria-hidden
          >
            <svg viewBox="-80 -80 160 160" className="h-[70%]"><Prop id={scene.prop} /></svg>
          </motion.div>
          <div className="absolute inset-x-0 bottom-[14%] px-6 text-left sm:px-12">
            <p className="hidden text-sm font-semibold uppercase tracking-[0.3em] text-gold sm:block">{scene.setting}</p>
            <p className="mt-2 font-display text-[20px] leading-none tracking-wide sm:text-[52px]">{scene.caption}</p>
            <div className="mt-2 flex flex-wrap items-center gap-3 sm:mt-3">
              <span className={`rounded-[6px] px-2 py-1 text-sm font-bold ${style.chip}`}>
                {style.icon} {style.label}
              </span>
              <span className="hidden text-sm text-ink/80 sm:inline">{scene.money}</span>
            </div>
          </div>
        </motion.div>
      </AnimatePresence>

      <div aria-hidden className="absolute inset-x-0 top-0 h-[8%] bg-black" />
      <div aria-hidden className="absolute inset-x-0 bottom-0 h-[8%] bg-black" />
      <div aria-hidden className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_center,transparent_40%,rgb(0_0_0/0.7)_100%)]" />

      <span className="absolute left-6 top-[10%] hidden rounded-[4px] border border-white/40 px-2 py-1 text-sm font-bold text-ink/80 sm:inline-block">
        PG · Policy Guidance
      </span>
      <span className="absolute right-6 top-[10%] hidden text-sm font-semibold uppercase tracking-[0.2em] text-ink/70 sm:inline">
        Sample trip · Niseko
      </span>

      <button
        onClick={onPlay}
        aria-label="Play the trailer"
        className="absolute left-1/2 top-[35%] flex h-14 w-14 -translate-x-1/2 -translate-y-1/2 items-center justify-center rounded-full bg-ink text-paper shadow-[0_0_60px_rgb(255_255_255/0.35)] transition group-hover:scale-110 sm:top-[42%] sm:h-24 sm:w-24"
      >
        <motion.span
          aria-hidden
          className="absolute inset-0 rounded-full border-2 border-ink"
          animate={{ scale: [1, 1.5], opacity: [0.6, 0] }}
          transition={{ repeat: Infinity, duration: 1.8 }}
        />
        <span className="ml-1 text-[20px] leading-none sm:text-[40px]">▶</span>
      </button>

      <div aria-hidden className="absolute inset-x-4 bottom-[2%] flex items-center gap-3 text-sm text-ink/70 sm:inset-x-6">
        <span>▶</span>
        <div className="h-1 flex-1 overflow-hidden rounded-full bg-white/20">
          <motion.div
            className="h-full bg-gold"
            animate={{ width: ["0%", "100%"] }}
            transition={{ duration: 3.2 * CUTS.length, repeat: Infinity, ease: "linear" }}
          />
        </div>
        <span>0:00 / 1:30</span>
        <span className="hidden rounded-[3px] border border-white/30 px-1 text-[14px] sm:inline">HD</span>
        <span className="hidden rounded-[3px] border border-white/30 px-1 text-[14px] sm:inline">CC</span>
      </div>
    </div>
  );
}
