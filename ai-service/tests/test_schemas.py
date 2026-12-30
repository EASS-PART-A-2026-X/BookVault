"""SearchPlan's own validation: the model's output is normalised like the backend does."""

import pytest
from pydantic import ValidationError

from app.schemas import SearchPlan, normalize_trope, series_key, trope_key


def test_trope_and_text_are_normalised() -> None:
    plan = SearchPlan(trope="  Enemies   to LOVERS ", text="  Ursula   Le Guin ", explanation="x")
    assert plan.trope == "enemies to lovers"
    assert plan.text == "Ursula Le Guin"


@pytest.mark.parametrize("field", ["trope", "text", "series"])
def test_blank_or_null_becomes_none(field: str) -> None:
    assert getattr(SearchPlan(**{field: "   "}, explanation="x"), field) is None
    assert getattr(SearchPlan(**{field: None}, explanation="x"), field) is None


@pytest.mark.parametrize(
    "fields",
    [
        {"genre": "Poetry"},
        {"min_rating": 0},
        {"min_rating": 6},
        {"read_status": "reading"},
        {"book_type": "trilogy"},
        {"book_type": "standalone", "series": "Dune"},
        {},
    ],
    ids=[
        "unknown-genre",
        "rating-0",
        "rating-6",
        "bad-status",
        "bad-type",
        "standalone-in-series",
        "no-explanation",
    ],
)
def test_invalid_plans_are_rejected(fields: dict[str, object]) -> None:
    values = {"explanation": "x", **fields} if fields else {}
    with pytest.raises(ValidationError):
        SearchPlan(**values)  # type: ignore[arg-type]


def test_the_model_explains_before_it_fills_in_filters() -> None:
    assert next(iter(SearchPlan.model_json_schema()["properties"])) == "explanation"


def test_a_named_series_needs_no_book_type() -> None:
    plan = SearchPlan(book_type="series", series=" The  Dune series ", explanation="x")
    assert (plan.series, plan.book_type) == ("The Dune series", None)


def test_series_key_ignores_case_hyphens_and_the_word_series() -> None:
    assert series_key("the DUNE Series") == series_key("Dune") == "dune"
    assert series_key("Hainish-Cycle") == series_key("hainish cycle")
    assert series_key("חולית") == "חולית"
    assert series_key("The Series") == "series"


def test_trope_key_ignores_hyphens_and_case() -> None:
    assert trope_key("Enemies-to-Lovers") == trope_key("enemies to lovers")
    assert normalize_trope("Slow-Burn") == "slow-burn"  # the stored spelling is kept
