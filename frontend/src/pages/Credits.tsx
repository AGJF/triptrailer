import { motion, useReducedMotion } from "motion/react";
import { useMemo, useState, type ReactNode } from "react";
import { Button, Card, Page, Title } from "../components/ui";
import { money, OUTCOME_STYLE } from "../lib/outcomes";
import type { RunResult } from "../lib/types";
import { clauseTitle } from "../scenes/clauses";
import { claimChecklist, crewRoll, gaps, insurerQuestions, outcomeCounts, questionsText, type CrewWork } from "../scenes/credits";

/** The end credits: what the trailer found, what to do next, and the crew that made it. */
export function Credits({ result, onWatchAgain, onNewTrailer }: {
  result: RunResult; onWatchAgain: () => void; onNewTrailer: () => void;
}) {
  const reduced = useReducedMotion();
  const counts = useMemo(() => outcomeCounts(result.scenes), [result.scenes]);
  const found = useMemo(() => gaps(result.scenes), [result.scenes]);
  const checklist = useMemo(() => claimChecklist(result.scenes), [result.scenes]);
  const questions = useMemo(() => insurerQuestions(result.scenes), [result.scenes]);
  const crew = useMemo(() => crewRoll(result), [result]);
  const totals = result.trace_totals;
  const [copied, setCopied] = useState(false);

  const copyAll = () => {
    navigator.clipboard?.writeText(questionsText(questions)).then(() => setCopied(true), () => setCopied(false));
  };

  return (
    <Page>
      <Title kicker="End credits">{result.policy_name ?? "Your trailer"}</Title>
      <p className="mt-2 text-base text-muted">
        {result.trip.destination}{result.plan ? ` · ${result.plan} plan${result.plan_assumed ? " (assumed)" : ""}` : ""}
      </p>

      <Section title="Coverage at a glance">
        <ul className="flex flex-wrap gap-2">
          {counts.map(({ outcome, count }) => (
            <li key={outcome} className={`rounded-full px-4 py-2 text-base font-semibold ${OUTCOME_STYLE[outcome].chip}`}>
              <span aria-hidden>{OUTCOME_STYLE[outcome].icon}</span> {OUTCOME_STYLE[outcome].label} · {count}
            </li>
          ))}
        </ul>
      </Section>

      {found.length > 0 && (
        <Section title="Your gaps">
          <ul className="space-y-2">
            {found.map(({ scene, estimatedCost, youPay }) => (
              <li key={scene.scenario_id} className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 border-b border-line pb-2 last:border-0">
                <span className="text-base text-ink">
                  <span className={OUTCOME_STYLE[scene.outcome].text} aria-hidden>{OUTCOME_STYLE[scene.outcome].icon} </span>
                  {scene.caption} <span className="text-sm text-muted">· {scene.setting}</span>
                </span>
                <span className="text-base text-ink">
                  {youPay == null ? <span className="text-muted">Amount not known, see the clause</span>
                    : <>You pay <span className="font-semibold">est. {money(youPay)}</span> <span className="text-sm text-muted">of est. {money(estimatedCost)}</span></>}
                </span>
              </li>
            ))}
          </ul>
        </Section>
      )}

      {questions.length > 0 && (
        <Section title="Questions for your insurer" action={
          <button type="button" onClick={copyAll} className="rounded-full border border-line px-3 py-1 text-sm text-ink hover:bg-ink/10">
            {copied ? "✓ Copied" : "Copy all questions"}
          </button>
        }>
          <ol className="list-decimal space-y-3 pl-6">
            {questions.map((q) => (
              <li key={q.scene.scenario_id} className="text-base text-ink">
                “{q.question}”
                <span className="block text-sm text-muted">
                  {q.clauses.length > 0 && <><span aria-hidden>📄</span> {q.clauses.map(clauseTitle).join(" vs ")} · </>}{q.scene.caption}
                </span>
              </li>
            ))}
          </ol>
        </Section>
      )}

      {checklist.length > 0 && (
        <Section title="Claim checklist">
          <ul className="space-y-1">
            {checklist.map((step) => (
              <li key={step} className="flex gap-2 text-base text-ink"><span className="text-covered" aria-hidden>✓</span>{step}</li>
            ))}
          </ul>
        </Section>
      )}

      <section className="mt-12 text-center" aria-labelledby="crew-title">
        <h2 id="crew-title" className="font-display text-[40px] tracking-wide text-ink sm:text-[56px]">The crew</h2>
        <dl className="mx-auto mt-6 max-w-2xl space-y-4">
          {crew.map((member, i) => (
            <motion.div key={`${member.role}-${member.agent}`} className="grid grid-cols-2 items-baseline gap-4 text-left"
              initial={reduced ? false : { opacity: 0, y: 24 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.2 + i * 0.15 }}>
              <dt className="text-right font-display text-[28px] leading-none tracking-wide text-gold">{member.role}</dt>
              <dd>
                <span className="block text-base font-semibold text-ink">{member.agent}</span>
                <span className="block text-sm text-muted">{workText(member.work)}</span>
              </dd>
            </motion.div>
          ))}
        </dl>
        {totals.calls > 0 && (
          <p className="mt-8 text-sm text-muted">
            {totals.calls} model calls · {(totals.input_tokens + totals.output_tokens).toLocaleString("en-SG")} tokens
            · {Math.round(totals.latency_ms / 1000)} s of model time
            {totals.est_cost_usd != null && <> · est. cost at paid-tier prices US${totals.est_cost_usd.toFixed(3)}</>}
          </p>
        )}
      </section>

      <div className="mt-12 flex flex-wrap justify-center gap-3">
        <Button onClick={onWatchAgain}><span aria-hidden>↺</span> Watch again</Button>
        <Button variant="secondary" onClick={onNewTrailer}>New trailer</Button>
      </div>
      <p className="mt-8 text-center text-sm text-muted">Explains your policy. Not financial or legal advice.</p>
    </Page>
  );
}

function workText(work: CrewWork): string {
  if (work.kind === "code") return "Code, no AI · checks every quote and works out the money";
  if (work.kind === "cached") return "From the cache · 0 calls this run";
  const calls = `${work.calls}\u00a0call${work.calls === 1 ? "" : "s"}`;
  const backup = work.backup ? " · switched to the backup model" : "";
  return `${work.models.join(", ")} · ${calls} · ${work.tokens.toLocaleString("en-SG")}\u00a0tokens · ${work.seconds}\u00a0s${backup}`;
}

function Section({ title, action, children }: { title: string; action?: ReactNode; children: ReactNode }) {
  return (
    <Card className="mt-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-sm font-semibold uppercase tracking-[0.2em] text-gold">{title}</h2>
        {action}
      </div>
      <div className="mt-4">{children}</div>
    </Card>
  );
}
