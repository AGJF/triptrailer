import type { RunEvent, RunLabels, RunResult, Upload } from "./types";

export class ApiError extends Error {
  code: string;

  constructor(code: string, message: string) {
    super(message);
    this.code = code;
  }
}

async function readError(response: Response): Promise<ApiError> {
  try {
    const body = await response.json();
    const detail = body.detail ?? {};
    return new ApiError(detail.error ?? "Error", detail.message ?? "Something went wrong. Please try again.");
  } catch {
    return new ApiError("Error", "Something went wrong. Please try again.");
  }
}

export async function getHealth(): Promise<{
  live: boolean; sample: boolean; sample_pdf_sha256: string | null; sample_labels: RunLabels | null;
}> {
  const response = await fetch("/api/health");
  if (!response.ok) throw new ApiError("Offline", "The TripTrailer server isn't reachable.");
  return response.json();
}

export async function uploadPolicy(file: File): Promise<Upload> {
  const form = new FormData();
  form.append("pdf", file);
  const response = await fetch("/api/uploads", { method: "POST", body: form });
  if (!response.ok) throw await readError(response);
  return response.json();
}

/** A finished run's recorded result, to watch it again. */
export async function getRunResult(runId: string): Promise<RunResult> {
  const response = await fetch(`/api/runs/${encodeURIComponent(runId)}/result`);
  if (!response.ok) throw await readError(response);
  return response.json();
}

export async function startRun(uploadId: string, plan: string, planAssumed: boolean, trip: string): Promise<{ run_id: string; labels: RunLabels }> {
  const response = await fetch("/api/runs", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ upload_id: uploadId, plan, plan_assumed: planAssumed, trip }),
  });
  if (!response.ok) throw await readError(response);
  return response.json();
}

/**
 * Subscribe to a run's events (or the recorded sample). EventSource reconnects by itself after a
 * dropped connection and sends Last-Event-ID, so the server resumes from the last event seen.
 */
export function openEvents(
  source: { runId: string } | { sample: true; speed?: number },
  onEvent: (event: RunEvent) => void,
  onConnection: (state: "open" | "reconnecting") => void,
): () => void {
  const url = "runId" in source ? `/api/runs/${source.runId}/events` : `/api/sample/events?speed=${source.speed ?? 1}`;
  const events = new EventSource(url);
  events.onopen = () => onConnection("open");
  events.onerror = () => onConnection("reconnecting");
  events.onmessage = (message) => {
    const event: RunEvent = JSON.parse(message.data);
    onEvent(event);
    if (event.type === "done" || event.type === "error") events.close();
  };
  return () => events.close();
}
