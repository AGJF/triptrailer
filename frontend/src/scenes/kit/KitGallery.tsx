import type { ReactNode } from "react";
import { Background } from "./backgrounds";
import { DependsCard, DoNowCallout, ClauseChip, QuestionCard, SpeechBubble, VerdictCallout } from "./callouts";
import { Advocate, Checker, Insurer, Traveller } from "./characters";
import { BACKGROUND_IDS, GROUND_Y, PROP_IDS, SCENE_H, SCENE_W } from "./ids";
import { Prop, Scale } from "./props";
import type { Outcome } from "../../lib/types";

/** Development-only page listing every kit piece (open /?kit or /?kit=<section>). */

function Tile({ title, children, viewBox = "-160 -330 320 360" }: { title: string; children: ReactNode; viewBox?: string }) {
  return (
    <figure className="rounded-[16px] border border-line bg-panel p-3">
      <svg viewBox={viewBox} className="w-full" role="img" aria-label={title}>{children}</svg>
      <figcaption className="mt-2 text-center text-sm text-muted">{title}</figcaption>
    </figure>
  );
}

function Section({ title, children, cols = "grid-cols-3" }: { title: string; children: ReactNode; cols?: string }) {
  return (
    <section className="mt-8">
      <h2 className="font-display text-[40px] tracking-wide text-gold">{title}</h2>
      <div className={`mt-4 grid gap-4 ${cols}`}>{children}</div>
    </section>
  );
}

const OUTCOMES: Outcome[] = ["covered", "partial", "not_covered", "depends", "disputed", "vague", "unverified", "incomplete"];

const SECTIONS: Record<string, () => ReactNode> = {
  backgrounds: () => (
    <Section title="Backgrounds" cols="grid-cols-2">
      {Object.entries({ outdoor: "city", indoor: "indoor" }).map(([kind, id]) => (
        <Tile key={kind} title={`${kind}: ${Object.keys(BACKGROUND_IDS).filter((k) => BACKGROUND_IDS[k] === kind).join(", ")}`}
          viewBox={`0 0 ${SCENE_W} ${SCENE_H}`}>
          <Background id={id} />
        </Tile>
      ))}
      <Tile title='Unknown id "volcano" → outdoor (city)' viewBox={`0 0 ${SCENE_W} ${SCENE_H}`}>
        <Background id="volcano" />
      </Tile>
    </Section>
  ),
  traveller: () => (
    <Section title="Traveller poses" cols="grid-cols-5">
      {["standing", "hurt", "happy", "worried", "dancing"].map((pose) => (
        <Tile key={pose} title={pose === "worried" ? "worried → hurt" : pose === "dancing" ? 'unknown "dancing" → standing' : pose}>
          <Traveller pose={pose} />
        </Tile>
      ))}
    </Section>
  ),
  characters: () => (
    <Section title="Lawyers and checker" cols="grid-cols-5">
      <Tile title="Advocate · standing"><Advocate /></Tile>
      <Tile title="Advocate · argue"><Advocate pose="argue" /></Tile>
      <Tile title="Advocate · shrug"><Advocate pose="shrug" /></Tile>
      <Tile title="Insurer · standing"><Insurer /></Tile>
      <Tile title="Insurer · argue"><Insurer pose="argue" /></Tile>
      <Tile title="Insurer · shrug"><Insurer pose="shrug" /></Tile>
      <Tile title="Checker · idle"><Checker /></Tile>
      <Tile title="Checker · scan"><Checker state="scan" /></Tile>
      <Tile title="Checker · reject ✗"><Checker state="reject" /></Tile>
      <Tile title="Checker · accept ✓"><Checker state="accept" /></Tile>
    </Section>
  ),
  props: () => (
    <Section title="Props" cols="grid-cols-6">
      {PROP_IDS.map((id) => (
        <Tile key={id} title={id} viewBox="-80 -80 160 160"><Prop id={id} /></Tile>
      ))}
      <Tile title="scale · tips left" viewBox="-80 -80 160 160"><Scale tilt={-1} /></Tile>
      <Tile title="scale · tips right" viewBox="-80 -80 160 160"><Scale tilt={1} /></Tile>
    </Section>
  ),
  callouts: () => (
    <Section title="Callouts" cols="grid-cols-2">
      <div className="flex flex-col items-start gap-3 rounded-[16px] border border-line bg-panel p-4">
        {OUTCOMES.map((o) => <VerdictCallout key={o} outcome={o} />)}
        <VerdictCallout outcome="vague" label="Policy gives two different limits" />
      </div>
      <div className="flex flex-col items-start gap-4 rounded-[16px] border border-line bg-panel p-4">
        <ClauseChip title="Clause 2.1" section="Medical expenses overseas" page={1} />
        <ClauseChip title="Definition: “you”" page={1} />
        <DoNowCallout steps={["Keep all original medical receipts", "Call the assistance line before admission"]} />
        <SpeechBubble who="Advocate" text="Daily medication isn't a flare-up." />
        <div className="self-end"><SpeechBubble who="Insurer" text="It's a pre-existing condition." tail="right" /></div>
        <QuestionCard question="Is an emergency from a condition treated daily covered under 2.1?" dependsOn="whether it was stable" />
        <DependsCard question="Were you skiing on a marked trail?" ifYes={{ outcome: "partial", payout_sgd: 700, you_pay_sgd: 300 }} />
        <DependsCard question="Was the phone with you when it was taken?" ifYes={{ outcome: "partial", payout_sgd: null, you_pay_sgd: null }} />
      </div>
    </Section>
  ),
  composed: () => (
    <Section title="Composed (how a scene will use the kit)" cols="grid-cols-2">
      <Tile title="Trip scene: ski_slope · hurt · snowboard" viewBox={`0 0 ${SCENE_W} ${SCENE_H}`}>
        <Background id="ski_slope" />
        <g transform={`translate(620 ${GROUND_Y}) scale(1.5)`}><Traveller pose="hurt" /></g>
        <g transform={`translate(860 ${GROUND_Y - 40}) scale(1.4)`}><Prop id="snowboard" /></g>
        <g transform={`translate(1150 ${GROUND_Y}) scale(1.2)`}><Checker state="accept" /></g>
      </Tile>
      <Tile title="Disputed scene: hospital · lawyers · scale" viewBox={`0 0 ${SCENE_W} ${SCENE_H}`}>
        <Background id="hospital" />
        <g transform={`translate(420 ${GROUND_Y}) scale(1.4)`}><Advocate pose="argue" /></g>
        <g transform={`translate(800 ${GROUND_Y - 60}) scale(2)`}><Scale tilt={0} /></g>
        <g transform={`translate(1180 ${GROUND_Y}) scale(-1.4 1.4)`}><Insurer pose="argue" /></g>
      </Tile>
    </Section>
  ),
};

export function KitGallery({ section }: { section: string }) {
  const shown = SECTIONS[section] ? [section] : Object.keys(SECTIONS);
  return (
    <main className="min-h-screen bg-paper p-8 text-ink">
      <h1 className="font-display text-[56px] tracking-wide">Scene kit</h1>
      {shown.map((key) => <div key={key}>{SECTIONS[key]()}</div>)}
    </main>
  );
}
