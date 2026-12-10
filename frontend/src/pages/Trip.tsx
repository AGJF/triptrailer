import { useState } from "react";
import { Button, Card, ErrorBox, Page, Title } from "../components/ui";
import { ApiError } from "../lib/api";

const EXAMPLE =
  "Me (34) and my 66-year-old mum, 7 days skiing in Niseko in January. She takes daily diabetes medication.";

type Props = {
  onStart: (trip: string) => Promise<void>;
};

export function Trip({ onStart }: Props) {
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function start() {
    setBusy(true);
    setError(null);
    try {
      await onStart(text.trim());
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Something went wrong. Please try again.");
      setBusy(false);
    }
  }

  return (
    <Page>
      <Title kicker="Scene 2 · Cast & location">Describe your trip</Title>
      <p className="mt-4 text-base text-muted">
        One or two sentences: where, how long, who's going (with ages), activities, and any health conditions.
      </p>
      <Card className="mt-6">
        <label htmlFor="trip" className="text-lg font-semibold">
          Your trip
        </label>
        <textarea
          id="trip"
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder={EXAMPLE}
          rows={4}
          maxLength={1000}
          className="mt-3 w-full rounded-[12px] border border-line p-4 text-base focus:border-primary"
        />
        <button onClick={() => setText(EXAMPLE)} className="mt-2 text-sm text-primary underline">
          Use the example
        </button>
        <p className="mt-4 rounded-[12px] bg-paper p-4 text-sm text-muted">
          🔒 Your PDF stays in memory and is never saved. This demo runs on a free AI tier that may use prompts to
          improve the provider's products, so please use a public policy wording, not a personal document.
        </p>
        {error && <ErrorBox message={error} />}
        <div className="mt-6">
          <Button onClick={start} disabled={busy || text.trim().length < 10}>
            {busy ? "Starting…" : "🎬 Make my trailer"}
          </Button>
        </div>
      </Card>
    </Page>
  );
}
