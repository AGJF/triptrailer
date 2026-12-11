import { motion } from "motion/react";
import type { ReactNode } from "react";
import type { RunLabels } from "../lib/types";

export function Page({ children }: { children: ReactNode }) {
  return (
    <motion.main
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0 }}
      transition={{ duration: 0.3 }}
      className="mx-auto w-full max-w-3xl px-4 py-8 sm:px-6 sm:py-12"
    >
      {children}
    </motion.main>
  );
}

/** A trailer-style title: small gold kicker above a big condensed headline. */
export function Title({ kicker, children }: { kicker: string; children: ReactNode }) {
  return (
    <div>
      <p className="text-sm font-semibold uppercase tracking-[0.3em] text-gold">{kicker}</p>
      <h1 className="mt-2 font-display text-[40px] leading-none tracking-wide sm:text-[56px]">{children}</h1>
    </div>
  );
}

export function Card({ children, className = "" }: { children: ReactNode; className?: string }) {
  return (
    <div className={`rounded-[16px] border border-line bg-panel p-6 shadow-[var(--shadow-card)] ${className}`}>
      {children}
    </div>
  );
}

type ButtonProps = {
  children: ReactNode;
  onClick?: () => void;
  disabled?: boolean;
  variant?: "primary" | "secondary";
  type?: "button" | "submit";
  ariaPressed?: boolean;
};

export function Button({ children, onClick, disabled, variant = "primary", type = "button", ariaPressed }: ButtonProps) {
  const style =
    variant === "primary"
      ? "bg-ink text-paper hover:bg-white shadow-[0_0_30px_rgb(255_255_255/0.15)]"
      : "bg-white/10 text-ink ring-1 ring-white/15 backdrop-blur hover:bg-white/15";
  return (
    <button
      type={type}
      onClick={onClick}
      disabled={disabled}
      aria-pressed={ariaPressed}
      className={`inline-flex items-center gap-2 rounded-[12px] px-6 py-3 text-base font-semibold transition active:scale-[0.98] disabled:cursor-not-allowed disabled:opacity-40 ${style}`}
    >
      {children}
    </button>
  );
}

export function ErrorBox({ message, children }: { message: string; children?: ReactNode }) {
  return (
    <div role="alert" className="mt-4 rounded-[12px] border border-notcovered/30 bg-notcovered/10 p-4 text-base">
      <p className="font-semibold text-notcovered">⚠ {message}</p>
      {children && <div className="mt-3 flex flex-wrap gap-3">{children}</div>}
    </div>
  );
}

function Badge({ children, tone, title }: { children: ReactNode; tone: string; title: string }) {
  return (
    <span title={title} className={`rounded-[6px] px-2 py-1 text-sm font-bold tracking-wide ${tone}`}>
      {children}
    </span>
  );
}

/** The run labels, always visible: how the run happened, what data it used, and any injected fault. */
export function LabelBadges({ labels }: { labels: RunLabels }) {
  if (labels.fixture) {
    return (
      <div className="flex flex-wrap gap-2" aria-label="Run labels">
        <Badge tone="bg-notcovered/15 text-notcovered" title="Handmade test scenes, not a recorded or live run">TEST FIXTURE</Badge>
      </div>
    );
  }
  return (
    <div className="flex flex-wrap gap-2" aria-label="Run labels">
      {labels.mode === "live" ? (
        <Badge tone="bg-notcovered text-paper" title="A real run happening now">● LIVE</Badge>
      ) : (
        <Badge tone="bg-primary/20 text-depends" title="A recorded real run, played back">▶ REPLAY</Badge>
      )}
      {labels.source === "seeded" ? (
        <Badge tone="bg-gold/15 text-gold" title="The fictional DemoSure policy">SEEDED · DemoSure</Badge>
      ) : (
        <Badge tone="bg-white/10 text-ink" title="A real insurer's policy">REAL POLICY</Badge>
      )}
      {labels.injected && (
        <Badge tone="bg-notcovered/15 text-notcovered" title="A fault was injected on purpose for the demo">INJECTED FAULT</Badge>
      )}
    </div>
  );
}

export function Header({ labels, onHome }: { labels?: RunLabels; onHome: () => void }) {
  return (
    <header className="sticky top-0 z-40 border-b border-white/5 bg-paper/70 backdrop-blur-md">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
        <button onClick={onHome} className="flex items-center gap-2 font-display text-[28px] leading-none tracking-wider">
          <span aria-hidden>🎬</span> TRIP<span className="text-gold">TRAILER</span>
        </button>
        {labels && <LabelBadges labels={labels} />}
      </div>
    </header>
  );
}

export const NOT_ADVICE = "Explains your policy. Not financial or legal advice.";
