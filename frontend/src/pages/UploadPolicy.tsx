import { useRef, useState } from "react";
import { Button, Card, ErrorBox, Page, Title } from "../components/ui";
import { ApiError, uploadPolicy } from "../lib/api";
import type { Upload } from "../lib/types";

const NOT_SURE = "__not_sure__";

type Props = {
  onUploaded: (upload: Upload, plan: string, planAssumed: boolean, file: File) => void;
  onSample: () => void;
};

export function UploadPolicy({ onUploaded, onSample }: Props) {
  const [file, setFile] = useState<File | null>(null);
  const [upload, setUpload] = useState<Upload | null>(null);
  const [choice, setChoice] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const [dragging, setDragging] = useState(false);
  const input = useRef<HTMLInputElement>(null);

  async function send(chosen: File) {
    setFile(chosen);
    setUpload(null);
    setError(null);
    setBusy(true);
    try {
      const result = await uploadPolicy(chosen);
      setUpload(result);
      setChoice(result.plans.length ? "" : "only");
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError("Error", "Something went wrong. Please try again."));
    } finally {
      setBusy(false);
    }
  }

  function continueToTrip() {
    if (!upload || !file) return;
    if (choice === NOT_SURE) onUploaded(upload, upload.plans[0] ?? "", true, file);
    else onUploaded(upload, choice === "only" ? "" : choice, false, file);
  }

  return (
    <Page>
      <Title kicker="Scene 1 · The script">Upload your policy</Title>
      <p className="mt-4 text-base text-muted">
        Use the insurer's policy wording PDF (the long document with all the terms), not your certificate.
      </p>

      <Card className="mt-6">
        <div
          role="button"
          tabIndex={0}
          aria-label="Choose a policy PDF"
          onClick={() => input.current?.click()}
          onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && input.current?.click()}
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragging(false);
            const dropped = e.dataTransfer.files[0];
            if (dropped) void send(dropped);
          }}
          className={`flex cursor-pointer flex-col items-center rounded-[12px] border-2 border-dashed p-8 text-center transition ${
            dragging ? "border-primary bg-primary/5" : "border-line"
          }`}
        >
          <span className="text-[28px]" aria-hidden>📄</span>
          <p className="mt-2 text-xl font-semibold">{file ? file.name : "Drop your policy PDF here"}</p>
          <p className="text-sm text-muted">or click to choose a file · up to 15 MB</p>
          <input
            ref={input}
            type="file"
            accept="application/pdf"
            className="hidden"
            onChange={(e) => e.target.files?.[0] && void send(e.target.files[0])}
          />
        </div>

        {busy && (
          <p role="status" className="mt-4 text-base text-muted">
            Reading the policy and finding its plans…
          </p>
        )}

        {error && (
          <ErrorBox message={error.message}>
            <Button variant="secondary" onClick={() => input.current?.click()}>
              Choose another file
            </Button>
            {error.code === "NoApiKey" && <Button onClick={onSample}>▶ Watch the sample</Button>}
          </ErrorBox>
        )}

        {upload && (
          <div className="mt-6">
            <p className="text-base">
              ✓ Read {upload.pages} pages{upload.seeded && " · this is the fictional DemoSure policy (SEEDED)"}.
            </p>
            {upload.plans.length > 0 && (
              <fieldset className="mt-4">
                <legend className="text-xl font-semibold">Which plan did you buy?</legend>
                <p className="text-sm text-muted">These plan names were found in your policy.</p>
                <div className="mt-3 flex flex-wrap gap-2">
                  {[...upload.plans, NOT_SURE].map((plan) => (
                    <label
                      key={plan}
                      className={`cursor-pointer rounded-full px-4 py-2 text-base ring-1 ${
                        choice === plan ? "bg-primary text-white ring-primary" : "bg-panel ring-line"
                      }`}
                    >
                      <input
                        type="radio"
                        name="plan"
                        value={plan}
                        checked={choice === plan}
                        onChange={() => setChoice(plan)}
                        className="sr-only"
                      />
                      {plan === NOT_SURE ? "Not sure" : plan}
                    </label>
                  ))}
                </div>
                {choice === NOT_SURE && (
                  <p className="mt-3 text-sm text-muted">
                    We'll assume the {upload.plans[0]} plan (the lowest) and show amounts as estimates. Check your
                    policy schedule.
                  </p>
                )}
              </fieldset>
            )}
            <div className="mt-6">
              <Button onClick={continueToTrip} disabled={!choice}>
                Next: describe your trip
              </Button>
            </div>
          </div>
        )}
      </Card>
    </Page>
  );
}
