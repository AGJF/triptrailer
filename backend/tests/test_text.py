import pytest

from app.text import clause_name, clean_display, normalise_for_match


def test_display_fixes_ligatures_but_keeps_line_breaks():
    assert clean_display("reﬂect\nwear") == "reflect\nwear"


def test_display_keeps_curly_quotes():
    assert clean_display("“Trip”") == "“Trip”"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("reﬂect", "reflect"),
        ("up to $500", "up to $500"),
        ("‘Trip’ means “your journey”", "'trip' means \"your journey\""),
        ("S$100 – S$200", "s$100 s$200"),
        ("accom-\nmodation", "accommodation"),
        ("pre-\nexisting", "preexisting"),
        ("pre-existing", "preexisting"),
        ("We  will\n\npay", "we will pay"),
        ("WE WILL PAY", "we will pay"),
    ],
)
def test_match_form(raw, expected):
    assert normalise_for_match(raw) == expected


def test_quote_matches_clause_despite_pdf_artefacts():
    clause = "4.2 We may reduce the amount we pay to reﬂect wear and tear,\nas we consider appropriate."
    quote = "we may reduce the amount we pay to reflect wear and tear, as we consider appropriate"
    assert normalise_for_match(quote) in normalise_for_match(clause)


@pytest.mark.parametrize("clause_id, expected", [
    ("4.3", "Clause 4.3"), ("Section 19-benefit-1", "Section 19"), ("Section 22", "Section 22"), ("travel-delay", "Clause travel-delay"),
])
def test_clause_names_hide_reader_suffixes(clause_id, expected):
    assert clause_name(clause_id) == expected
