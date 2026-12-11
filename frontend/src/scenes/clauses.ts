import type { CitationFix, ClauseRef, Scene, Verdict } from "../lib/types";

/** Runs recorded before clause types were sent only have the id and section to go on. */
export function isDefinition(clause: ClauseRef): boolean {
  if (clause.type) return clause.type === "definition";
  return clause.id.startsWith("def-") || /definition/i.test(clause.section);
}

/** The defined word: the quoted term the definition opens with, else the words of its id. */
function definedTerm(clause: ClauseRef): string {
  const quoted = clause.text.match(/^\s*["“]([^"”]{1,40})["”]/);
  if (quoted) return quoted[1];
  return clause.id.replace(/^def-/, "").replace(/-/g, " ");
}

const NAMED_PART = /^(?:section|part|chapter|clause)\s+[\w.]+/i;

/** A clause id as the traveller reads it: "Clause 4.3", or "Section 19" for "Section 19-benefit-1". */
export function clauseName(id: string): string {
  return id.match(NAMED_PART)?.[0] ?? `Clause ${id}`;
}

/** How a clause is named on screen: "Clause 4.3", "Section 19", or 'Definition: "you"' for definitions. */
export function clauseTitle(clause: ClauseRef): string {
  return isDefinition(clause) ? `Definition: “${definedTerm(clause)}”` : clauseName(clause.id);
}

const rank = (clause: ClauseRef) => (isDefinition(clause) ? 2 : clause.type === "benefit" ? 0 : 1);

/** Benefit clauses first, definitions last, otherwise in the order the lawyers cited them. */
export function orderClauses(clauses: ClauseRef[]): ClauseRef[] {
  return clauses.map((clause, i) => ({ clause, i }))
    .sort((a, b) => rank(a.clause) - rank(b.clause) || a.i - b.i)
    .map(({ clause }) => clause);
}

/** The clause that explains a "not covered" verdict: an exclusion if one is cited, else the first main clause. */
export function decidingClause(scene: Scene): ClauseRef | null {
  if (scene.outcome !== "not_covered") return null;
  const main = orderClauses(scene.clauses).filter((c) => !isDefinition(c));
  return main.find((c) => c.type === "exclusion") ?? main[0] ?? null;
}

/**
 * The words a lawyer's case rests on: their first citation of a clause that isn't a definition
 * (else their first citation), with the quote they used.
 */
export function decidingQuote(verdict: Verdict, clauses: ClauseRef[]): ClauseRef | null {
  const cited = verdict.citations.map((c) => {
    const known = clauses.find((k) => k.id === c.clause_id);
    return known ? { ...known, quote: c.quote } : null;
  }).filter((c): c is ClauseRef => c !== null);
  return cited.find((c) => !isDefinition(c)) ?? cited[0] ?? null;
}

/** Shortens a quote to one line, cutting at a word and marking the cut. */
export function shortQuote(quote: string, max = 70): string {
  const text = quote.trim().replace(/\s+/g, " ");
  if (text.length <= max) return text;
  const cut = text.slice(0, max);
  return `${cut.slice(0, cut.lastIndexOf(" ") > 0 ? cut.lastIndexOf(" ") : max).replace(/[,;:.]$/, "")}…`;
}

/** What the checker says when it rejects a citation, naming the clause it rejected. */
export function rejectionText(fix: CitationFix | undefined): string {
  if (!fix) return "✗ Not in your policy";
  return fix.problem === "no_such_clause"
    ? `✗ ${clauseName(fix.clause_id)} — not in your policy`
    : `✗ Quote not in ${clauseName(fix.clause_id)}`;
}

/**
 * Splits a clause's full text around its quote so the drawer can highlight it; null when the quote
 * isn't found word for word (the drawer then shows the quote separately).
 */
export function splitAtQuote(text: string, quote: string): [string, string, string] | null {
  const at = quote ? text.toLowerCase().indexOf(quote.toLowerCase()) : -1;
  return at === -1 ? null : [text.slice(0, at), text.slice(at, at + quote.length), text.slice(at + quote.length)];
}

/** Scenes in trip order by day; scenes without a day keep their place after the dated ones. */
export function scenesByDay(scenes: Scene[]): Scene[] {
  return scenes.map((scene, i) => ({ scene, i }))
    .sort((a, b) => (a.scene.day ?? Infinity) - (b.scene.day ?? Infinity) || a.i - b.i)
    .map(({ scene }) => scene);
}
