"""Policy PDF text extraction with input checks."""

from dataclasses import dataclass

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
