from pathlib import Path

import pymupdf
import pytest

from app.pdf import MAX_BYTES, NoText, NotPdf, TooLarge, extract_pages

REPO = Path(__file__).resolve().parents[2]
DEMOSURE = REPO / "data" / "demo_policy" / "demosure.pdf"
REAL_POLICIES = REPO / "data" / "policies"


def make_pdf(*page_texts: str) -> bytes:
    doc = pymupdf.open()
    for text in page_texts:
        page = doc.new_page()
        page.insert_textbox(pymupdf.Rect(50, 50, 550, 800), text, fontsize=11)
    data = doc.tobytes()
    doc.close()
    return data


def test_extracts_pages_numbered_from_one():
    text = "We will pay for medical expenses. " * 10
    pages = extract_pages(make_pdf(text, text))
    assert [p.number for p in pages] == [1, 2]
    assert "medical expenses" in pages[0].text


def test_rejects_non_pdf():
    with pytest.raises(NotPdf):
        extract_pages(b"hello, this is a text file")


def test_rejects_corrupt_pdf():
    with pytest.raises(NotPdf):
        extract_pages(b"%PDF-1.7 this is not really a pdf")


def test_rejects_too_large():
    with pytest.raises(TooLarge):
        extract_pages(b"%PDF" + b"0" * MAX_BYTES)


def test_rejects_pdf_without_text():
    with pytest.raises(NoText):
        extract_pages(make_pdf("", ""))


def test_errors_carry_a_user_message():
    with pytest.raises(NoText) as err:
        extract_pages(make_pdf(""))
    assert "scan" in err.value.user_message


def test_demosure_ligatures_are_cleaned():
    pages = extract_pages(DEMOSURE.read_bytes())
    assert "ﬂ" not in "".join(p.text for p in pages)
    assert "reflect wear and tear" in " ".join(p.text for p in pages)


def test_demosure_clause_4_1_stays_split_across_pages():
    """The phone trap depends on the $500 item limit sitting on the page after 4.1 starts.

    Rebuilding demosure.pdf after an edit can move the page break; this test catches that.
    """
    page1, page2 = (p.text.strip() for p in extract_pages(DEMOSURE.read_bytes()))
    body1 = page1.rsplit("DemoSure (fictional)", 1)[0].strip()
    assert body1.endswith("personal belongings")
    assert page2.startswith("during the trip")
    assert "$500 for any one item" in page2


@pytest.mark.parametrize(("name", "pages"), [("singlife.pdf", 57), ("fwd.pdf", 47)])
def test_real_policies_are_text_based(name, pages):
    path = REAL_POLICIES / name
    if not path.exists():
        pytest.skip(f"{name} is not committed; download it to data/policies/")
    extracted = extract_pages(path.read_bytes())
    assert len(extracted) == pages
    assert sum(len(p.text) for p in extracted) > 50_000
