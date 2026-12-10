const STEPS = ["The script", "Cast & location", "Premiere"];

/** Where the user is in the three-step flow. */
export function Steps({ current }: { current: 0 | 1 | 2 }) {
  return (
    <ol className="mx-auto flex max-w-3xl items-center gap-2 px-4 pt-6 sm:px-6" aria-label="Progress">
      {STEPS.map((label, i) => (
        <li key={label} className="flex flex-1 items-center gap-2" aria-current={i === current ? "step" : undefined}>
          <span
            className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-sm font-bold ${
              i < current ? "bg-covered text-white" : i === current ? "bg-primary text-white" : "bg-line text-muted"
            }`}
          >
            {i < current ? "✓" : i + 1}
          </span>
          <span className={`hidden text-sm font-semibold sm:inline ${i === current ? "text-ink" : "text-muted"}`}>
            {label}
          </span>
          {i < STEPS.length - 1 && <span className={`h-[2px] flex-1 ${i < current ? "bg-covered/40" : "bg-line"}`} />}
        </li>
      ))}
    </ol>
  );
}
