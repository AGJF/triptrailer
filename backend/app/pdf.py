"""Policy PDF text extraction with input checks."""

import re
from collections import Counter
from dataclasses import dataclass, replace

import pymupdf

from app.text import clean_display

MAX_BYTES = 15 * 1024 * 1024
MIN_TEXT_CHARS = 200


class PdfError(Exception):
    """Base class for PDFs the app cannot use. `user_message` is safe to show in the UI."""

    user_message = "We couldn't read this file."


class NotPdf(PdfError):
    user_message = "This file isn't a PDF. Please upload the policy wording as a PDF."


class TooLarge(PdfError):
    user_message = "This PDF is over 15 MB. Please upload the insurer's policy wording PDF."


class NoText(PdfError):
    user_message = (
        "We can't read any text in this PDF. It may be a scan. "
        "Download the insurer's policy wording PDF instead."
    )


@dataclass(frozen=True)
class Page:
    number: int
    text: str


def extract_pages(pdf_bytes: bytes) -> list[Page]:
    """Return the text of each page, numbered from 1, after NFKC clean-up."""
    if len(pdf_bytes) > MAX_BYTES:
        raise TooLarge()
    if not pdf_bytes.startswith(b"%PDF"):
        raise NotPdf()
    try:
        doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    except Exception as exc:
        raise NotPdf() from exc

    with doc:
        pages = [Page(number=i + 1, text=clean_display(page.get_text())) for i, page in enumerate(doc)]

    if sum(len(p.text.strip()) for p in pages) < MIN_TEXT_CHARS:
        raise NoText()
    return pages


def _line_shape(line: str) -> str:
    return re.sub(r"\d+", "#", line.strip().lower())


def remove_running_lines(pages: list[Page]) -> list[Page]:
    """Drop headers and footers: lines that repeat at the same position on most pages.

    Only the first two and last two non-blank lines of each page are candidates, and a line counts
    as a header or footer only if the same text sits at the same position on at least 60% of pages.
    Digits are ignored, so "Page 1 of 2" and "Page 2 of 2" match. Body headings that repeat at
    different positions (such as "What is not covered") are kept.
    """
    if len(pages) < 2:
        return pages
    positions = (0, 1, -1, -2)
    counts: Counter[tuple[int, str]] = Counter()
    for page in pages:
        lines = [l for l in page.text.splitlines() if l.strip()]
        for pos in positions:
            if -len(lines) <= pos < len(lines):
                counts[(pos, _line_shape(lines[pos]))] += 1
    threshold = max(2, -(-len(pages) * 3 // 5))
    running = {key for key, n in counts.items() if n >= threshold}

    cleaned = []
    for page in pages:
        lines = page.text.splitlines()
        non_blank = [i for i, l in enumerate(lines) if l.strip()]
        drop = set()
        for pos in positions:
            if -len(non_blank) <= pos < len(non_blank):
                idx = non_blank[pos]
                if (pos, _line_shape(lines[idx])) in running:
                    drop.add(idx)
        cleaned.append(replace(page, text="\n".join(l for i, l in enumerate(lines) if i not in drop)))
    return cleaned
