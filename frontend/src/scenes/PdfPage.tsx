import type { PdfLink } from "../lib/pdf";

/** "PDF page N": a link that opens the policy at that page, or plain text, with a note when one explains why. */
export function PdfPage({ page, link, showNote = false }: { page: number; link: PdfLink; showNote?: boolean }) {
  if (link.href) {
    return (
      <a href={link.href} target="_blank" rel="noopener noreferrer"
        className="rounded-[4px] text-gold underline decoration-gold/50 underline-offset-4 hover:decoration-gold">
        PDF page {page}<span aria-hidden> ↗</span>
      </a>
    );
  }
  return (
    <span title={link.note ?? undefined}>
      PDF page {page}
      {showNote && link.note && <span className="text-muted"> ({link.note})</span>}
    </span>
  );
}
