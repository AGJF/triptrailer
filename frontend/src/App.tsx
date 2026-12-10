import { AnimatePresence } from "motion/react";
import { useEffect, useState } from "react";
import { Steps } from "./components/Steps";
import { Card, Header, Page } from "./components/ui";
import { getHealth, startRun } from "./lib/api";
import { OUTCOME_STYLE, money } from "./lib/outcomes";
import type { RunLabels, RunResult, Upload } from "./lib/types";
import { Landing } from "./pages/Landing";
import { Processing } from "./pages/Processing";
import { Trip } from "./pages/Trip";
import { UploadPolicy } from "./pages/UploadPolicy";

type Screen =
  | { name: "landing" }
  | { name: "upload" }
  | { name: "trip"; upload: Upload; plan: string; planAssumed: boolean }
  | { name: "processing"; source: { runId: string } | { sample: true }; labels: RunLabels }
  | { name: "movie"; result: RunResult };

const SAMPLE_LABELS: RunLabels = { mode: "replay", source: "seeded", injected: false };

export default function App() {
  const [screen, setScreen] = useState<Screen>({ name: "landing" });
  const [health, setHealth] = useState<{ live: boolean | null; sample: boolean | null }>({ live: null, sample: null });

  useEffect(() => {
    getHealth()
      .then(setHealth)
      .catch(() => setHealth({ live: false, sample: false }));
  }, []);

  const home = () => setScreen({ name: "landing" });
  const watchSample = () => setScreen({ name: "processing", source: { sample: true }, labels: SAMPLE_LABELS });
  const labels =
    screen.name === "processing" ? screen.labels : screen.name === "movie" ? screen.result.labels : undefined;

  return (
    <div className="grain min-h-screen">
      <Header labels={labels} onHome={home} />
      {screen.name === "upload" && <Steps current={0} />}
      {screen.name === "trip" && <Steps current={1} />}
      <AnimatePresence mode="wait">
        {screen.name === "landing" && (
          <Landing
            key="landing"
            live={health.live}
            sample={health.sample}
            onStart={() => setScreen({ name: "upload" })}
            onSample={watchSample}
          />
        )}
        {screen.name === "upload" && (
          <UploadPolicy
            key="upload"
            onSample={watchSample}
            onUploaded={(upload, plan, planAssumed) => setScreen({ name: "trip", upload, plan, planAssumed })}
          />
        )}
        {screen.name === "trip" && (
          <Trip
            key="trip"
            onStart={async (trip) => {
              const started = await startRun(screen.upload.upload_id, screen.plan, screen.planAssumed, trip);
              setScreen({ name: "processing", source: { runId: started.run_id }, labels: started.labels });
            }}
          />
        )}
        {screen.name === "processing" && (
          <Processing
            key="processing"
            source={screen.source}
            labels={screen.labels}
            onDone={(result) => setScreen({ name: "movie", result })}
            onBack={() => setScreen({ name: "upload" })}
            onSample={watchSample}
          />
        )}
        {screen.name === "movie" && <ResultSummary key="movie" result={screen.result} />}
      </AnimatePresence>
    </div>
  );
}

/** Temporary until the movie player is built: one line per scene. */
function ResultSummary({ result }: { result: RunResult }) {
  return (
    <Page>
      <h1 className="text-xl font-bold">Your trailer is ready</h1>
      <div className="mt-6 space-y-3">
        {result.scenes.map((scene) => {
          const style = OUTCOME_STYLE[scene.outcome];
          return (
            <Card key={scene.scenario_id}>
              <p className="text-sm text-muted">{scene.setting}</p>
              <p className="text-lg font-semibold">{scene.caption}</p>
              <p className={`mt-2 text-base font-semibold ${style.text}`}>
                {style.icon} {scene.label ?? style.label} · insurer pays {money(scene.money.insurer_pays_sgd)}
              </p>
            </Card>
          );
        })}
      </div>
    </Page>
  );
}
