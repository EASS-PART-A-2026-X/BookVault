"""Pydantic schemas: the API's request/response contract (separate from ORM models)."""

from datetime import datetime
from enum import Enum
from typing import Annotated, Literal, Self

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationInfo,
    field_validator,
    model_validator,
)


# (str, Enum) per the assignment spec; equivalent to StrEnum for our purposes.
class Genre(str, Enum):  # noqa: UP042
    FANTASY = "Fantasy"
    ROMANCE = "Romance"
    SCI_FI = "Sci-Fi"
    THRILLER = "Thriller"
    NON_FICTION = "Non-Fiction"
    MYSTERY = "Mystery"
    HISTORICAL = "Historical"


# Whitespace is stripped *before* the length check, so "   " is rejected.
NonEmptyStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Rating = Annotated[int, Field(ge=1, le=5)]

TROPE_MAX_LENGTH = 50
MAX_TROPES_PER_BOOK = 20

# One trope: 1-50 characters after trimming.
TropeName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=TROPE_MAX_LENGTH)
]
TropeList = Annotated[list[TropeName], Field(max_length=MAX_TROPES_PER_BOOK)]


def normalize_trope(name: str) -> str:
    """ "  Enemies   to Lovers " -> "enemies to lovers": one spelling per trope."""
    return " ".join(name.split()).lower()


def normalize_tropes(names: list[str]) -> list[str]:
    """Normalise each trope and drop duplicates, keeping the first-seen order."""
    return list(dict.fromkeys(normalize_trope(name) for name in names))


BookType = Literal["standalone", "series"]
SERIES_MAX_LENGTH = 100
SeriesName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=SERIES_MAX_LENGTH)
]


def check_series(name: str | None, info: ValidationInfo) -> str | None:
    """A series needs a name, and only a series has one. Runs on series_name, which comes
    after book_type, so the error lands on the field to fix."""
    if "book_type" not in info.data:  # book_type itself is wrong: one error is enough
        return name
    if info.data["book_type"] == "series":
        if name is None:
            raise ValueError("Series name is required for a book in a series")
        return " ".join(name.split())
    if name is not None:
        raise ValueError('Only a book with book_type "series" has a series name')
    return None


class BookBase(BaseModel):
    title: NonEmptyStr
    author: NonEmptyStr
    genre: Genre
    # Rating and review are allowed even for unread books (e.g. a DNF review).
    rating: Rating | None = None
    is_read: bool = False
    review: str | None = None
    # Free-form tags, e.g. ["enemies to lovers", "found family"].
    tropes: TropeList = []
    book_type: BookType | None = None  # None = not said
    series_name: SeriesName | None = Field(default=None, validate_default=True)


class BookCreate(BookBase):
    """Payload for POST /books."""

    @field_validator("tropes")
    @classmethod
    def clean_tropes(cls, value: list[str]) -> list[str]:
        return normalize_tropes(value)

    _series = field_validator("series_name")(check_series)


class BookUpdate(BaseModel):
    """Payload for PUT /books/{id}: every field optional, same constraints.

    Only fields the client actually sends are applied (see `exclude_unset`).
    """

    title: NonEmptyStr | None = None
    author: NonEmptyStr | None = None
    genre: Genre | None = None
    rating: Rating | None = None
    is_read: bool | None = None
    review: str | None = None
    # Replaces the whole list when sent; [] removes all tropes.
    tropes: TropeList | None = None
    # Sent together: changing book_type also sets or clears the series name.
    book_type: BookType | None = None
    series_name: SeriesName | None = Field(default=None, validate_default=True)

    _series = field_validator("series_name")(check_series)

    @field_validator("tropes")
    @classmethod
    def clean_tropes(cls, value: list[str] | None) -> list[str] | None:
        return None if value is None else normalize_tropes(value)

    @model_validator(mode="after")
    def reject_null_required_fields(self) -> Self:
        # Fields may be omitted, but an explicit null would violate NOT NULL in the DB.
        # rating and review stay nullable so a client can clear them; send [] (not
        # null) to clear tropes.
        for field in ("title", "author", "genre", "is_read", "tropes"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class ErrorResponse(BaseModel):
    """Body of error responses raised with HTTPException (e.g. 404)."""

    detail: str


class HealthResponse(BaseModel):
    """Body of GET /health."""

    status: Literal["ok"]


class BookRead(BookBase):
    """Response body: the stored book, built straight from the ORM object."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    updated_at: datetime
    # Where the cover picture is; None when there is none (yet: see cover_pending).
    cover_url: str | None = None
    cover_pending: bool = False
    cover_is_own: bool = False  # a picture the owner uploaded

    @field_validator("tropes", mode="before")
    @classmethod
    def trope_names(cls, value: list[object]) -> list[object]:
        # The ORM gives Trope objects; the API returns their names.
        return [getattr(item, "name", item) for item in value]


# ---------------------------------------------------------------- Accounts

USERNAME_PATTERN = r"^[a-z0-9_.]{3,30}$"
PASSWORD_MIN_LENGTH = 8
PASSWORD_MAX_LENGTH = 128


def _normalize_username(value: object) -> object:
    return value.strip().lower() if isinstance(value, str) else value


# Trimmed and lower-cased *before* the pattern check (StringConstraints alone checks the
# pattern first), so "  Gal_A " becomes "gal_a" instead of being rejected.
Username = Annotated[
    str, StringConstraints(pattern=USERNAME_PATTERN), BeforeValidator(_normalize_username)
]
# Passwords are taken exactly as typed (no trimming).
Password = Annotated[
    str, StringConstraints(min_length=PASSWORD_MIN_LENGTH, max_length=PASSWORD_MAX_LENGTH)
]
DisplayName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]
Bio = Annotated[str, StringConstraints(strip_whitespace=True, max_length=280)]

# Deliberately simple: something@domain.tld, no spaces. Whether the address really works
# is proven by the reset email arriving, not by a stricter pattern.
EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
EMAIL_MAX_LENGTH = 254


def _normalize_email(value: object) -> object:
    return value.strip().lower() if isinstance(value, str) else value


# Trimmed and lower-cased, so each address belongs to at most one account.
Email = Annotated[
    str,
    StringConstraints(pattern=EMAIL_PATTERN, max_length=EMAIL_MAX_LENGTH),
    BeforeValidator(_normalize_email),
]


class RegisterRequest(BaseModel):
    """POST /auth/register. Display name defaults to the username. The email is private:
    it's only used for confirmation and password reset links."""

    username: Username
    email: Email
    password: Password
    display_name: DisplayName | None = None


class LoginRequest(BaseModel):
    """POST /auth/login. Not validated beyond types: a wrong value just fails to log in."""

    username: str
    password: str


class UserRead(BaseModel):
    """The logged-in user's own account (GET /auth/me)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    display_name: str
    bio: str
    is_public: bool
    # Only ever returned to its owner. None for accounts made before emails existed.
    email: str | None
    email_verified: bool
    avatar_url: str | None  # their profile picture
    created_at: datetime


class PasswordResetRequest(BaseModel):
    """POST /auth/password-reset. Not validated beyond length: the answer is the same
    whether or not the address belongs to an account."""

    email: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=320)]


class PasswordResetConfirm(BaseModel):
    """POST /auth/password-reset/confirm: the token from the emailed link."""

    token: Annotated[str, StringConstraints(min_length=1, max_length=200)]
    new_password: Password


class PasswordChange(BaseModel):
    """POST /auth/password: change it while logged in."""

    current_password: str
    new_password: Password


class EmailChange(BaseModel):
    """PUT /auth/email: needs the current password, so a stolen session can't redirect
    reset emails and take over the account."""

    email: Email
    current_password: str


class UsernameChange(BaseModel):
    """PUT /auth/username: needs the current password, because it's the name you log in with."""

    username: Username
    current_password: str


class EmailConfirm(BaseModel):
    """POST /auth/email/confirm: the token from the emailed link."""

    token: Annotated[str, StringConstraints(min_length=1, max_length=200)]


class AccountDelete(BaseModel):
    """POST /auth/delete-account: needs the password, because it can't be undone."""

    current_password: str


class MessageResponse(BaseModel):
    detail: str


class ProfileUpdate(BaseModel):
    """PATCH /users/me: change only what's sent. None of these may be null."""

    display_name: DisplayName | None = None
    bio: Bio | None = None
    is_public: bool | None = None

    @model_validator(mode="after")
    def reject_nulls(self) -> Self:
        for field in self.model_fields_set:
            if getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


# ------------------------------------------------------------------ Social

# How the logged-in viewer relates to another user.
#   "self"      it's you
#   "none"      you don't follow them
#   "requested" you asked to follow (their profile is private) and they haven't answered
#   "following" you follow them
FollowStatus = Literal["self", "none", "requested", "following"]


class UserSummary(BaseModel):
    """A row in search results and follower lists."""

    username: str
    display_name: str
    is_public: bool
    avatar_url: str | None
    follow_status: FollowStatus


class ProfileRead(UserSummary):
    """GET /users/{username}. Name, bio and counts are visible to every logged-in user;
    the books themselves only when `can_view_books`."""

    bio: str
    created_at: datetime
    book_count: int
    follower_count: int
    following_count: int
    # True for yourself, for public profiles, and for private ones you follow.
    can_view_books: bool
    # They follow you (accepted), shown as "Follows you".
    follows_you: bool


class FollowResult(BaseModel):
    """POST /users/{username}/follow."""

    follow_status: FollowStatus


class FollowRequestRead(UserSummary):
    """An incoming, unanswered follow request. `follow_status` says whether you follow
    the person asking, so the UI can offer to follow them back."""

    requested_at: datetime


class GenreStats(BaseModel):
    genre: Genre
    books: int
    read: int


class RatingCount(BaseModel):
    rating: int
    books: int


class ReadingStats(BaseModel):
    """GET /books/stats: the reader's own vault in numbers."""

    books: int
    read: int
    # Of the rated books; None when nothing is rated.
    average_rating: float | None
    # The genre with the most read books (then the better rated one); None before the first.
    favorite_genre: Genre | None
    genres: list[GenreStats]  # most books first; only genres they have
    ratings: list[RatingCount]  # always 5 down to 1


class SeriesCount(BaseModel):
    """One entry of GET /series: a series and how many of your books are in it."""

    name: str
    book_count: int


class TropeCount(BaseModel):
    """One entry of GET /tropes: a trope and how many books have it."""

    name: str
    book_count: int


# --------------------------------------------------------------- AI search

QUESTION_MAX_LENGTH = 300


class AiSearchRequest(BaseModel):
    """POST /ai/search."""

    question: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=QUESTION_MAX_LENGTH),
    ] = Field(examples=["unread fantasy with found family"])


class SearchPlan(BaseModel):
    """The filters the AI read from a question (ai-service/app/schemas.py). Validated again
    here: the AI's answer is a suggestion until it passes. Null = not asked for."""

    genre: Genre | None
    read_status: Literal["read", "unread"] | None
    min_rating: Rating | None
    trope: TropeName | None
    book_type: BookType | None
    series: SeriesName | None
    text: Annotated[str, StringConstraints(max_length=100)] | None
    explanation: Annotated[str, StringConstraints(max_length=300)]


class AiBook(BaseModel):
    """A match named by the AI service. Only the id is used; the book itself is then read
    from our own database."""

    id: int


class AiAnswer(BaseModel):
    """What the AI service must answer for us to use it."""

    plan: SearchPlan
    books: list[AiBook]


class AiSearchResponse(BaseModel):
    plan: SearchPlan
    books: list[BookRead]
