"""Text clean-up for policy PDFs.

Two forms are used:
- display text: what the user reads; only invisible artefacts are fixed.
- match text: used by the Verifier to compare quotes with clause text; aggressive and lossy.
"""

import re
import unicodedata

_QUOTES = str.maketrans({
    "‘": "'",
    "’": "'",
    "‚": "'",
    "‛": "'",
    "′": "'",
    "“": '"',
    "”": '"',
    "„": '"',
    "‟": '"',
    "″": '"',
})
_DASHES = re.compile(r"[‐‑‒–—―−­]")
_SPACES = re.compile(r"\s+")


def clean_display(text: str) -> str:
    """Fix ligatures and odd spaces (NFKC) but keep the policy's wording and line breaks."""
    return unicodedata.normalize("NFKC", text)


def normalise_for_match(text: str) -> str:
    """Reduce text to a canonical form so a correct quote matches however the PDF stored it.

    Hyphens are removed entirely rather than joined at line breaks, because a line-end hyphen
    can be a real one ("pre-\\nexisting") or a word split ("accom-\\nmodation"). Dropping every
    hyphen on both sides makes both cases compare equal.
    """
    text = unicodedata.normalize("NFKC", text)
    text = text.translate(_QUOTES)
    text = _DASHES.sub("-", text)
    text = re.sub(r"-\s*", "", text)
    text = _SPACES.sub(" ", text)
    return text.strip().casefold()


_NAMED_PART = re.compile(r"(?:section|part|chapter|clause)\s+[\w.]+", re.IGNORECASE)
AMOUNT = re.compile(r"S?\$[\d,]+(?:\.\d+)?")


def clause_name(clause_id: str) -> str:
    """A clause id as the traveller reads it: "Clause 4.3", or "Section 19" for "Section 19-benefit-1"."""
    named = _NAMED_PART.match(clause_id)
    return named.group(0) if named else f"Clause {clause_id}"
