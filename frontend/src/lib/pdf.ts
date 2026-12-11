/** Where the player can open the policy PDF (D32). */
export interface PdfSources {
  /** The file uploaded in this browser session, as an object URL, with its SHA-256. */
  uploaded: { url: string; sha256: string } | null;
  /** SHA-256 of the committed DemoSure PDF, served at /api/sample-policy.pdf. */
  sampleSha256: string | null;
}

export const SAMPLE_PDF_URL = "/api/sample-policy.pdf";

/** A PDF page as the player shows it: a link, or plain text with an optional note saying why there is no link. */
export interface PdfLink {
  href: string | null;
  note: string | null;
}

export const NOT_STORED = "PDF not stored, for privacy";
export const NO_LINK: PdfLink = { href: null, note: null };

/**
 * Links one PDF page only when this browser has the exact PDF the run read. The match is by hash,
 * so a replay of a different or edited policy never opens the wrong document. A run with a hash but
 * no matching file is a real policy whose PDF was never saved; a run without a hash (older
 * recordings, test fixtures) gets no note.
 */
export function pdfHref(page: number, runSha256: string | null | undefined, sources: PdfSources): PdfLink {
  if (!runSha256) return { href: null, note: null };
  if (sources.uploaded?.sha256 === runSha256) return { href: `${sources.uploaded.url}#page=${page}`, note: null };
  if (sources.sampleSha256 === runSha256) return { href: `${SAMPLE_PDF_URL}#page=${page}`, note: null };
  return { href: null, note: NOT_STORED };
}

export async function sha256Hex(file: Blob): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", await file.arrayBuffer());
  return Array.from(new Uint8Array(digest), (b) => b.toString(16).padStart(2, "0")).join("");
}
