import { AnimatePresence } from "motion/react";
import { useCallback, useEffect, useRef, useState } from "react";
import { Steps } from "./components/Steps";
import { Header } from "./components/ui";
import { getHealth, getRunResult, startRun } from "./lib/api";
import { pdfHref, sha256Hex, type PdfSources } from "./lib/pdf";
import type { RunLabels, RunResult, Upload } from "./lib/types";
import { Landing } from "./pages/Landing";
import { Credits } from "./pages/Credits";
import { Movie } from "./pages/Movie";
import { Processing } from "./pages/Processing";
import { Trip } from "./pages/Trip";
import { UploadPolicy } from "./pages/UploadPolicy";

type Screen =
  | { name: "loading" }
  | { name: "landing" }
  | { name: "upload" }
  | { name: "trip"; upload: Upload; plan: string; planAssumed: boolean }
  | { name: "processing"; source: { runId: string } | { sample: true }; labels: RunLabels }
  | { name: "movie"; result: RunResult }
  | { name: "credits"; result: RunResult };

const SAMPLE_LABELS: RunLabels = { mode: "replay", source: "seeded", injected: false };

export default function App() {
  const [screen, setScreen] = useState<Screen>(() => (devParam("run") ? { name: "loading" } : { name: "landing" }));
  const [health, setHealth] = useState<{
    live: boolean | null; sample: boolean | null; sample_pdf_sha256?: string | null; sample_labels?: RunLabels | null;
  }>(
    { live: null, sample: null });
  // The uploaded PDF stays in this browser only (it is never saved on the server), so the player can open its pages.
  const [uploaded, setUploaded] = useState<PdfSources["uploaded"]>(null);
  const uploadedUrl = useRef<string | null>(null);

  const keepUploadedPdf = useCallback((file: File) => {
    if (uploadedUrl.current) URL.revokeObjectURL(uploadedUrl.current);
    const url = URL.createObjectURL(file);
    uploadedUrl.current = url;
    setUploaded(null);
    sha256Hex(file)
      .then((sha256) => { if (uploadedUrl.current === url) setUploaded({ url, sha256 }); })
      .catch(() => undefined);
  }, []);

  useEffect(() => {
    getHealth()
      .then(setHealth)
      .catch(() => setHealth({ live: false, sample: false }));
    // Development only: /?run=<id> opens a recorded run straight in the player; ?run=fixtures plays
    // one test fixture per outcome.
    const runId = devParam("run");
    const load = runId === "fixtures"
      ? import("./scenes/fixtures").then((m) =>
        m.makeResult(Object.entries(m.FIXTURES).map(([name, scene]) => ({ ...scene, scenario_id: name }))))
      : runId ? getRunResult(runId) : null;
    const opening: "movie" | "credits" = devParam("credits") !== null ? "credits" : "movie";
    load?.then((result) => setScreen(opening === "credits" ? { name: "credits", result } : { name: "movie", result })).catch(() => setScreen({ name: "landing" }));
    return () => {
      if (uploadedUrl.current) URL.revokeObjectURL(uploadedUrl.current);
    };
  }, []);

  const home = () => setScreen({ name: "landing" });
  const watchSample = () =>
    setScreen({ name: "processing", source: { sample: true }, labels: health.sample_labels ?? SAMPLE_LABELS });
  const labels =
    screen.name === "processing" ? screen.labels
      : screen.name === "movie" || screen.name === "credits" ? screen.result.labels : undefined;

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
            onUploaded={(upload, plan, planAssumed, file) => {
              keepUploadedPdf(file);
              setScreen({ name: "trip", upload, plan, planAssumed });
            }}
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
        {screen.name === "movie" && (
          <Movie key="movie" result={screen.result} startAt={devNumber("scene") - 1} freezeAtBeat={devNumber("beat") || undefined}
            pdfLink={(page) => pdfHref(page, screen.result.pdf_sha256, { uploaded, sampleSha256: health.sample_pdf_sha256 ?? null })}
            onCredits={() => setScreen({ name: "credits", result: screen.result })} />
        )}
        {screen.name === "credits" && (
          <Credits key="credits" result={screen.result}
            onWatchAgain={() => setScreen({ name: "movie", result: screen.result })}
            onNewTrailer={() => setScreen({ name: "upload" })} />
        )}
      </AnimatePresence>
    </div>
  );
}

/**
 * Development-only URL parameters for reviewing the player: ?run=<id> opens a recorded run,
 * &scene=<n> starts at scene n, &beat=<n> freezes the scene after its first n beats, &credits opens the end credits.
 */
function devParam(name: string): string | null {
  return import.meta.env.DEV ? new URLSearchParams(window.location.search).get(name) : null;
}

function devNumber(name: string): number {
  const n = Number(devParam(name));
  return Number.isInteger(n) && n > 0 ? n : 0;
}
