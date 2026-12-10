"""Build demosure.pdf from demosure.md.

Usage (from the repo root, with the backend venv active):
    python data/demo_policy/build_pdf.py
"""

import html
from pathlib import Path

import pymupdf

HERE = Path(__file__).parent
SOURCE = HERE / "demosure.md"
OUTPUT = HERE / "demosure.pdf"

PAGE = pymupdf.paper_rect("a4")
BODY = PAGE + (60, 60, -60, -100)
CSS = """
body { font-family: sans-serif; font-size: 11pt; line-height: 1.4; }
h1 { font-size: 18pt; margin-bottom: 6pt; }
h2 { font-size: 13pt; margin-top: 14pt; margin-bottom: 4pt; }
p { margin-top: 0; margin-bottom: 6pt; }
"""


def markdown_to_html(text: str) -> str:
    parts = []
    for block in text.strip().split("\n\n"):
        line = html.escape(block.strip())
        if line.startswith("# "):
            parts.append(f"<h1>{line[2:]}</h1>")
        elif line.startswith("## "):
            parts.append(f"<h2>{line[3:]}</h2>")
        else:
            parts.append(f"<p>{line}</p>")
    return "\n".join(parts)


def build() -> None:
    story = pymupdf.Story(html=markdown_to_html(SOURCE.read_text(encoding="utf-8")), user_css=CSS)
    writer = pymupdf.DocumentWriter(str(OUTPUT))
    more = True
    while more:
        device = writer.begin_page(PAGE)
        more, _ = story.place(BODY)
        story.draw(device)
        writer.end_page()
    writer.close()

    doc = pymupdf.open(OUTPUT)
    for number, page in enumerate(doc, start=1):
        footer = pymupdf.Rect(60, PAGE.height - 50, PAGE.width - 60, PAGE.height - 30)
        page.insert_textbox(
            footer,
            f"DemoSure (fictional) · Page {number} of {doc.page_count}",
            fontsize=9,
            align=pymupdf.TEXT_ALIGN_CENTER,
        )
    doc.saveIncr()
    print(f"Wrote {OUTPUT} ({doc.page_count} pages)")


if __name__ == "__main__":
    build()
