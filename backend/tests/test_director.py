from app.agents.director import conflict_question

NOTE = "Summary table: S$600 per article (Plus). Clause text: S$700 for any article."


def test_a_conflict_question_naming_both_amounts_is_kept():
    question = "Your summary table says S$600 per article, but Section 19 says S$700. Which limit applies to my claim?"
    assert conflict_question(question, NOTE) == question


def test_a_conflict_question_missing_an_amount_is_rebuilt_from_the_note():
    question = conflict_question("Which baggage limit applies to my phone?", NOTE)
    assert "S$600" in question and "S$700" in question
    assert question.endswith("Which limit applies to my claim?")
    assert len(question) <= 200
