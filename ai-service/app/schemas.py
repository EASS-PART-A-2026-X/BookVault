"""Typed contracts: the agent's output (SearchPlan) and the HTTP API.

Genre and the limits mirror book-vault/app/schemas.py, so every plan the model
produces is a query the backend accepts.
"""

from enum import Enum
from typing import Annotated, Literal, Self

from pydantic import BaseModel, Field, StringConstraints, field_validator, model_validator


class Genre(str, Enum):  # noqa: UP042  (same declaration as the backend)
    FANTASY = "Fantasy"
    ROMANCE = "Romance"
    SCI_FI = "Sci-Fi"
    THRILLER = "Thriller"
    NON_FICTION = "Non-Fiction"
    MYSTERY = "Mystery"
    HISTORICAL = "Historical"


TROPE_MAX_LENGTH = 50
SERIES_MAX_LENGTH = 100
QUESTION_MAX_LENGTH = 300


def normalize_trope(name: str) -> str:
    """Same rule as the backend: trim, collapse spaces, lower case."""
    return " ".join(name.split()).lower()


def trope_key(name: str) -> str:
    """Looser key for matching what the model wrote to a stored trope:
    "Enemies-to-Lovers" and "enemies to lovers" are the same trope."""
    return normalize_trope(name.replace("-", " ").replace("_", " "))


def series_key(name: str) -> str:
    """Looser key for matching what the model wrote to a stored series: "the Dune series"
    and "Dune" are the same series. Works for any alphabet."""
    words = " ".join(name.replace("-", " ").split()).casefold()
    return words.removeprefix("the ").removesuffix(" series") or words


class SearchPlan(BaseModel):
    """The filters that answer the reader's question. Leave a field null when the
    question doesn't ask for it; never guess."""

    # First on purpose: the model writes the fields in this order. With the explanation last,
    # Claude Haiku often named a series there and left the filter itself empty (eval/results.md).
    explanation: str = Field(
        max_length=300,
        description="One short sentence telling the reader how the question was understood.",
    )
    genre: Genre | None = Field(
        default=None, description="Only when the question names or clearly implies a genre."
    )
    read_status: Literal["read", "unread"] | None = Field(
        default=None,
        description=(
            '"read" for books already finished, "unread" for to-be-read / not started / '
            "haven't read. Null when the question doesn't say."
        ),
    )
    min_rating: int | None = Field(
        default=None,
        ge=1,
        le=5,
        description=(
            "Minimum star rating 1-5. 'Five stars' -> 5, 'four stars or more' -> 4, "
            "'favourites' / 'loved' / 'best' / 'highly rated' -> 4. Null otherwise."
        ),
    )
    trope: str | None = Field(
        default=None,
        max_length=TROPE_MAX_LENGTH,
        description=(
            "One trope, spelled exactly like one returned by list_my_tropes. Null if the "
            "question names no trope or none of the reader's tropes matches it."
        ),
    )
    book_type: Literal["standalone", "series"] | None = Field(
        default=None,
        description=(
            '"standalone" for books that are not part of a series, "series" for books in '
            "any series. Null when the question doesn't ask, or names one series."
        ),
    )
    series: str | None = Field(
        default=None,
        max_length=SERIES_MAX_LENGTH,
        description=(
            "One series the question names, spelled exactly like one returned by "
            "list_my_series. Null if it names no series or the reader doesn't have it."
        ),
    )
    text: str | None = Field(
        default=None,
        max_length=100,
        description=(
            "An author or title (or part of one) the question names, e.g. 'Tolkien' or "
            "'Dune'. Null otherwise."
        ),
    )

    @field_validator("trope")
    @classmethod
    def _normalise_trope(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return normalize_trope(value) or None

    @field_validator("text", "series")
    @classmethod
    def _strip_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return " ".join(value.split()) or None

    @model_validator(mode="after")
    def _one_series_is_enough(self) -> Self:
        """A named series already means "in a series"."""
        if self.series is not None:
            if self.book_type == "standalone":
                raise ValueError("a stand-alone book has no series: set one of them to null")
            self.book_type = None
        return self


Question = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=QUESTION_MAX_LENGTH),
]


class SearchRequest(BaseModel):
    question: Question = Field(examples=["unread fantasy with found family"])


class VaultBook(BaseModel):
    """A book exactly as the backend's BookRead returns it (the frontend's Book type)."""

    id: int
    title: str
    author: str
    genre: Genre
    rating: int | None
    is_read: bool
    review: str | None
    tropes: list[str]
    book_type: Literal["standalone", "series"] | None = None
    series_name: str | None = None
    created_at: str
    updated_at: str


class SearchResponse(BaseModel):
    plan: SearchPlan
    books: list[VaultBook]


class ErrorResponse(BaseModel):
    detail: str
