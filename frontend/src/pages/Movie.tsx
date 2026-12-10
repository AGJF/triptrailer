import { useMemo, useState } from "react";
import { Button, Page, Title } from "../components/ui";
import { OUTCOME_STYLE } from "../lib/outcomes";
import type { RunResult } from "../lib/types";
import { scenesByDay } from "../scenes/clauses";
import { SceneView } from "../scenes/SceneView";

/** The premiere: plays the run's scenes one at a time. */
export function Movie({ result, startAt = 0, freezeAtBeat }: { result: RunResult; startAt?: number; freezeAtBeat?: number }) {
  const scenes = useMemo(() => scenesByDay(result.scenes), [result.scenes]);
  const [index, setIndex] = useState(Math.max(0, Math.min(startAt, scenes.length - 1)));
  const scene = scenes[index];
  const plan = result.plan ? ` · ${result.plan} plan${result.plan_assumed ? " (assumed)" : ""}` : "";

  return (
    <Page>
      <div className="flex flex-wrap items-end justify-between gap-3">
        <Title kicker="The premiere">{result.policy_name ?? "Your trailer"}</Title>
        <p className="text-sm text-muted">{result.trip.destination}{plan}</p>
      </div>

      <div className="mt-6">
        <SceneView key={scene.scenario_id} scene={scene} freezeAtBeat={freezeAtBeat} />
      </div>

      <nav className="mt-6 flex items-center justify-between gap-3" aria-label="Scenes">
        <Button variant="secondary" onClick={() => setIndex((i) => i - 1)} disabled={index === 0}>← Back</Button>
        <ol className="flex gap-2">
          {scenes.map((s, i) => (
            <li key={s.scenario_id}>
              <button type="button" onClick={() => setIndex(i)} aria-current={i === index ? "step" : undefined}
                aria-label={`Scene ${i + 1}: ${OUTCOME_STYLE[s.outcome].label}`}
                className={`h-3 w-3 rounded-full ${i === index ? OUTCOME_STYLE[s.outcome].solid : "bg-line"}`} />
            </li>
          ))}
        </ol>
        <Button onClick={() => setIndex((i) => i + 1)} disabled={index === scenes.length - 1}>Next →</Button>
      </nav>
    </Page>
  );
}
