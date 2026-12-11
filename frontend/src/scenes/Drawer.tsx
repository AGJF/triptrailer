import { motion, useReducedMotion } from "motion/react";
import { useEffect, useRef, type ReactNode } from "react";
import { LabelBadges } from "../components/ui";
import { money, OUTCOME_STYLE } from "../lib/outcomes";
import type { ClauseRef, RunLabels, Scene, Verdict } from "../lib/types";
import { clauseName, clauseTitle, isDefinition, orderClauses, rejectionText, splitAtQuote } from "./clauses";
import { PdfPage } from "./PdfPage";
import type { PdfLink } from "../lib/pdf";

const ROLE_NAME = { advocate: "Advocate", insurer: "Insurer's lawyer" } as const;
const FOCUSABLE = 'a[href], button:not([disabled]), [tabindex]:not([tabindex="-1"])';

/**
 * "Read more": the full clauses behind a scene, both lawyers' arguments on debate scenes, and the
 * citations the checker rejected. A modal dialog: focus stays inside, Esc closes it, and focus
 * returns to whatever opened it.
 */
export function Drawer({ scene, labels, onClose, pdfLink, focusClauseId }: {
  scene: Scene; labels: RunLabels; onClose: () => void; pdfLink: (page: number) => PdfLink; focusClauseId?: string | null;
}) {
  const reduced = useReducedMotion();
  const panel = useRef<HTMLDivElement>(null);
  const close = useRef<HTMLButtonElement>(null);
  const onCloseRef = useRef(onClose);

  useEffect(() => {
    onCloseRef.current = onClose;
  }, [onClose]);

  useEffect(() => {
    const opener = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    close.current?.focus();
    if (focusClauseId) document.getElementById(clauseAnchor(focusClauseId))?.scrollIntoView?.({ block: "start" });

    function onKey(event: KeyboardEvent) {
      if (event.key === "Escape") {
        event.preventDefault();
        onCloseRef.current();
        return;
      }
      if (event.key !== "Tab" || !panel.current) return;
      const items = Array.from(panel.current.querySelectorAll<HTMLElement>(FOCUSABLE));
      if (items.length === 0) return;
      const first = items[0];
      const last = items[items.length - 1];
      const inside = panel.current.contains(document.activeElement);
      if (event.shiftKey && (document.activeElement === first || !inside)) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && (document.activeElement === last || !inside)) {
        event.preventDefault();
        first.focus();
      }
    }
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("keydown", onKey);
      opener?.focus();
    };
  }, [focusClauseId]);

  const debate = scene.dispute && (scene.outcome === "disputed" || scene.outcome === "vague") ? scene.dispute : null;

  return (
    <div className="fixed inset-0 z-50 flex justify-end">
      <div className="absolute inset-0 bg-paper/70" onClick={onClose} aria-hidden />
      <motion.div ref={panel} role="dialog" aria-modal="true" aria-labelledby="drawer-title"
        initial={reduced ? false : { x: 48, opacity: 0 }} animate={{ x: 0, opacity: 1 }} transition={{ duration: 0.3 }}
        className="relative h-full w-full max-w-[640px] overflow-y-auto border-l border-line bg-panel p-6 shadow-[var(--shadow-card)]">
        <div className="flex items-start justify-between gap-4">
          <div>
            <LabelBadges labels={labels} />
            <p className="mt-4 text-sm font-semibold uppercase tracking-[0.2em] text-gold">Read more</p>
            <h2 id="drawer-title" className="mt-1 text-[28px] font-semibold leading-tight text-ink">{scene.caption}</h2>
          </div>
          <button ref={close} type="button" onClick={onClose} aria-label="Close"
            className="rounded-[12px] px-3 py-1 text-[28px] leading-none text-muted hover:bg-white/10 hover:text-ink">✕</button>
        </div>

        {scene.citation_fixes.length > 0 && (
          <Section title="Citations the checker rejected">
            <ul className="space-y-2">
              {scene.citation_fixes.map((fix) => (
                <li key={`${fix.role}-${fix.clause_id}-${fix.problem}`}
                  className="rounded-[12px] border border-notcovered/60 bg-paper px-4 py-3 text-base text-ink">
                  <span className="font-semibold">{ROLE_NAME[fix.role]}:</span>{" "}
                  <span className="text-notcovered">{rejectionText(fix)}</span>
                </li>
              ))}
            </ul>
            <p className="mt-2 text-sm text-muted">
              {scene.outcome === "unverified" ? "The retry failed too, so this answer is hidden." : "The lawyer retried with a real clause."}
            </p>
          </Section>
        )}

        {scene.notes.length > 0 && (
          <Section title="Checker's notes">
            <ul className="space-y-1 text-base text-ink">
              {scene.notes.map((note) => <li key={note}>{note}</li>)}
            </ul>
          </Section>
        )}

        {debate && (
          <Section title="The arguments">
            <div className="space-y-3">
              <Argument verdict={debate.advocate} clauses={scene.clauses} />
              <Argument verdict={debate.insurer} clauses={scene.clauses} />
            </div>
          </Section>
        )}

        {scene.clauses.length > 0 && (
          <Section title="The policy wording">
            <div className="space-y-3">
              {orderClauses(scene.clauses).map((clause) => (
                <ClauseText key={clause.id} clause={clause} link={pdfLink(clause.page)} />
              ))}
            </div>
          </Section>
        )}
      </motion.div>
    </div>
  );
}

const clauseAnchor = (id: string) => `clause-${id.replace(/[^\w-]/g, "_")}`;

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="mt-8">
      <h3 className="text-sm font-semibold uppercase tracking-[0.2em] text-muted">{title}</h3>
      <div className="mt-3">{children}</div>
    </section>
  );
}

/** One lawyer's full argument, labelled as theirs; their estimate is not checked by the Verifier. */
function Argument({ verdict, clauses }: { verdict: Verdict; clauses: ClauseRef[] }) {
  const style = OUTCOME_STYLE[verdict.outcome];
  const cited = verdict.citations.map((c) => {
    const clause = clauses.find((ref) => ref.id === c.clause_id);
    return clause ? clauseTitle(clause) : clauseName(c.clause_id);
  });
  return (
    <article className={`rounded-[16px] border bg-paper px-4 py-3 ${verdict.role === "advocate" ? "border-primary" : "border-notcovered/70"}`}>
      <p className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-sm font-semibold uppercase tracking-[0.2em] text-muted">{ROLE_NAME[verdict.role]}</span>
        <span className={`text-sm font-semibold ${style.text}`}><span aria-hidden>{style.icon}</span> {style.label}</span>
      </p>
      <p className="mt-2 text-base text-ink">{verdict.reasoning}</p>
      {verdict.claimed_payout_sgd != null && (
        <p className="mt-2 text-sm text-muted">Their estimate: {money(verdict.claimed_payout_sgd)} (not checked)</p>
      )}
      {verdict.depends_on && <p className="mt-1 text-sm text-depends">It may depend on: {verdict.depends_on}</p>}
      {verdict.wording_unclear && <p className="mt-1 text-sm text-amber">≈ Says the wording is unclear</p>}
      {cited.length > 0 && <p className="mt-1 text-sm text-muted">Cites: {Array.from(new Set(cited)).join(", ")}</p>}
    </article>
  );
}

/** A clause's full text, with the quoted words highlighted where they appear. */
function ClauseText({ clause, link }: { clause: ClauseRef; link: PdfLink }) {
  const parts = splitAtQuote(clause.text, clause.quote);
  return (
    <figure id={clauseAnchor(clause.id)} className="scroll-mt-6 rounded-[16px] border border-line bg-paper px-4 py-3">
      <figcaption className="text-sm text-muted">
        <span aria-hidden>📄</span> <span className="font-semibold text-gold">{clauseTitle(clause)}</span>
        {!isDefinition(clause) && clause.section ? ` · ${clause.section}` : ""} · <PdfPage page={clause.page} link={link} showNote />
      </figcaption>
      <p className="mt-2 whitespace-pre-line text-base text-ink">
        {parts ? (
          <>{parts[0]}<mark className="rounded-[4px] bg-gold/20 px-1 text-ink">{parts[1]}</mark>{parts[2]}</>
        ) : clause.text}
      </p>
      {!parts && clause.quote && (
        <p className="mt-2 text-sm text-muted">Quoted: “<mark className="rounded-[4px] bg-gold/20 px-1 text-ink">{clause.quote}</mark>”</p>
      )}
    </figure>
  );
}
