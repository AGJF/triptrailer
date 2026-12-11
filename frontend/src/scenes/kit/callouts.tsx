import { useState } from "react";
import { OUTCOME_STYLE } from "../../lib/outcomes";
import { ifYesText } from "../money";
import type { IfYes, Outcome } from "../../lib/types";

/** The scene's verdict: icon plus label in the outcome colour, never colour alone. */
export function VerdictCallout({ outcome, label }: { outcome: Outcome; label?: string | null }) {
  const style = OUTCOME_STYLE[outcome];
  const text = label ?? style.label;
  return (
    <div className={`inline-flex items-center gap-3 rounded-[12px] border-2 bg-paper/90 px-4 py-2 ${style.text}`}
      style={{ borderColor: "currentColor" }}>
      <span className={`flex h-8 w-8 items-center justify-center rounded-full text-xl font-bold text-paper ${style.solid}`} aria-hidden>
        {style.icon}
      </span>
      <span className={`font-display leading-none tracking-wide ${text.length > 16 ? "max-w-[220px] text-[28px]" : "text-[40px]"}`}>{text}</span>
    </div>
  );
}

/** A cited clause; opens the "Read more" drawer. */
export function ClauseChip({ title, section, page, onOpen }: { title: string; section?: string; page: number; onOpen?: () => void }) {
  return (
    <button type="button" onClick={onOpen}
      className="inline-flex items-center gap-2 rounded-full border border-gold/60 bg-paper/90 px-3 py-1 text-sm text-ink hover:bg-gold/10">
      <span aria-hidden>📄</span>
      <span className="font-semibold text-gold">{title}</span>
      <span className="text-muted">{section && <span className="hidden sm:inline">{section} · </span>}PDF page {page}</span>
    </button>
  );
}

/** What to do now to keep a claim valid. */
export function DoNowCallout({ steps }: { steps: string[] }) {
  return (
    <div className="rounded-[12px] border border-line bg-paper/90 px-4 py-3">
      <p className="text-sm font-semibold uppercase tracking-[0.2em] text-gold">Do this now</p>
      <ul className="mt-2 space-y-1">
        {steps.map((step) => (
          <li key={step} className="flex gap-2 text-base text-ink">
            <span className="text-covered" aria-hidden>✓</span>
            {step}
          </li>
        ))}
      </ul>
    </div>
  );
}

/** A lawyer's speech bubble; the tail points down towards whoever says it. */
export function SpeechBubble({ who, text, tail = "left", source }: {
  who: "Advocate" | "Insurer"; text: string; tail?: "left" | "right"; source?: string;
}) {
  const accent = who === "Advocate" ? "border-primary" : "border-notcovered/70";
  return (
    <div className={`relative max-w-[340px] rounded-[16px] border-2 ${accent} bg-ink px-4 py-3 text-paper`}>
      <p className="flex items-center justify-between gap-3 text-sm font-semibold opacity-70">
        <span className="uppercase tracking-[0.2em]">{who}</span>
        {source && <span><span aria-hidden>📄</span> {source}</span>}
      </p>
      <p className="text-base font-semibold">{text}</p>
      <span aria-hidden className={`absolute -bottom-3 h-6 w-6 rotate-45 border-b-2 border-r-2 ${accent} bg-ink ${tail === "left" ? "left-8" : "right-8"}`} />
    </div>
  );
}

/** The question to send the insurer (disputed and vague scenes), ready to copy. */
export function QuestionCard({ question, dependsOn }: { question: string; dependsOn?: string | null }) {
  const [copied, setCopied] = useState(false);
  const copy = () => {
    navigator.clipboard?.writeText(question).then(() => setCopied(true), () => setCopied(false));
  };
  return (
    <div className="rounded-[16px] border border-amber/60 bg-paper/90 px-4 py-3">
      <div className="flex items-center justify-between gap-3">
        <p className="text-sm font-semibold uppercase tracking-[0.2em] text-amber">Ask your insurer</p>
        <button type="button" onClick={copy}
          className="rounded-full border border-line px-3 py-1 text-sm text-ink hover:bg-ink/10">
          {copied ? "✓ Copied" : "Copy question"}
        </button>
      </div>
      <p className="mt-1 text-base text-ink">“{question}”</p>
      {dependsOn && <p className="mt-2 text-sm text-muted">It may depend on: {dependsOn}</p>}
    </div>
  );
}

/** A question only the traveller can answer (depends scenes), with what each answer means. */
export function DependsCard({ question, ifYes }: { question: string; ifYes?: IfYes | null }) {
  return (
    <div className="rounded-[16px] border border-depends/60 bg-paper/90 px-4 py-3">
      <p className="text-sm font-semibold uppercase tracking-[0.2em] text-depends">It depends on you</p>
      <p className="mt-1 text-xl font-semibold text-ink">{question}</p>
      {ifYes && <p className={`mt-2 text-base ${OUTCOME_STYLE[ifYes.outcome].text}`}>{ifYesText(ifYes)}</p>}
      <p className="text-base text-muted">If not → it may not be covered; check the clause</p>
    </div>
  );
}
