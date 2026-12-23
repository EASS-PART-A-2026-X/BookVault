"""SQLAlchemy ORM models: how data is stored (separate from API schemas)."""

import os
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    Column,
    Enum,
    ForeignKey,
    LargeBinary,
    String,
    Table,
    Text,
    UniqueConstraint,
    event,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.cover_key import cover_key
from app.database import Base
from app.schemas import Genre

# Look for book covers on the internet (see app/covers.py).
COVER_LOOKUP = os.getenv("COVER_LOOKUP", "true").strip().lower() not in {"0", "false", "no", "off"}


def utcnow() -> datetime:
    return datetime.now(UTC)


class User(Base):
    """An account. Usernames are stored lower case, so they're unique ignoring case."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(30), unique=True, index=True)
    display_name: Mapped[str] = mapped_column(String(50))
    bio: Mapped[str] = mapped_column(String(280), default="")
    # Private by default: others must request to follow before seeing books.
    is_public: Mapped[bool] = mapped_column(default=False)
    password_hash: Mapped[str] = mapped_column(String(255))
    # Private; only for confirmation and reset links. Lower case. NULL for accounts made
    # before emails existed (SQLite's unique index allows any number of NULLs).
    email: Mapped[str | None] = mapped_column(String(254), unique=True, index=True, default=None)
    # True once they opened the link we emailed to this address. Changing it starts over.
    email_verified: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)

    picture: Mapped["UserPicture | None"] = relationship(
        cascade="all, delete-orphan", lazy="selectin"
    )

    @property
    def avatar_url(self) -> str | None:
        return f"/avatars/{self.picture.token}" if self.picture else None


class UserPicture(Base):
    """A profile picture the user uploaded. No row: their initials are shown."""

    __tablename__ = "user_pictures"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    token: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    image: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
    media_type: Mapped[str] = mapped_column(String(20))


class AuthSession(Base):
    """A login. Only a SHA-256 hash of the cookie token is stored, so a leaked
    database can't be used to log in."""

    __tablename__ = "auth_sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    expires_at: Mapped[datetime]

    user: Mapped[User] = relationship(lazy="joined")


class PasswordReset(Base):
    """A password reset link. Like sessions, only a SHA-256 hash of the token is stored.
    Single use: all of a user's reset rows are deleted once one is used."""

    __tablename__ = "password_resets"

    id: Mapped[int] = mapped_column(primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime]
    expires_at: Mapped[datetime]

    user: Mapped[User] = relationship(lazy="joined")


class EmailConfirmation(Base):
    """A "confirm your email" link (only a hash of its token). It proves one address, so it
    does nothing once the account has moved to another one."""

    __tablename__ = "email_confirmations"

    id: Mapped[int] = mapped_column(primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    email: Mapped[str] = mapped_column(String(254))
    created_at: Mapped[datetime]
    expires_at: Mapped[datetime]

    user: Mapped[User] = relationship(lazy="joined")


class Follow(Base):
    """follower -> followee. "pending" until a private followee accepts; following a
    public profile is "accepted" straight away. Declining deletes the row."""

    __tablename__ = "follows"
    __table_args__ = (UniqueConstraint("follower_id", "followee_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    follower_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    followee_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(10))  # "pending" | "accepted"
    created_at: Mapped[datetime] = mapped_column(default=utcnow)

    follower: Mapped[User] = relationship(foreign_keys=[follower_id], lazy="joined")
    followee: Mapped[User] = relationship(foreign_keys=[followee_id], lazy="joined")


# Many-to-many link between books and tropes. Rows are removed with either side.
book_tropes = Table(
    "book_tropes",
    Base.metadata,
    Column("book_id", ForeignKey("books.id", ondelete="CASCADE"), primary_key=True),
    Column("trope_id", ForeignKey("tropes.id", ondelete="CASCADE"), primary_key=True),
)


class Trope(Base):
    """A reusable tag such as "enemies to lovers". Names are stored normalised
    (trimmed, single spaces, lower case), so each trope exists once."""

    __tablename__ = "tropes"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(50), unique=True, index=True)


class Cover(Base):
    """What we know about the cover of one title + author, shared by everyone who has that
    book. No row: not looked up yet. No image: none found, look again after retry_at."""

    __tablename__ = "covers"

    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    # Random, for GET /covers/{token}.
    token: Mapped[str | None] = mapped_column(String(32), unique=True, index=True, default=None)
    # Deferred: lists of books don't load the pictures.
    image: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True, default=None)
    media_type: Mapped[str | None] = mapped_column(String(20), default=None)
    retry_at: Mapped[datetime | None] = mapped_column(default=None)


class OwnCover(Base):
    """A picture the reader chose for one of their books. Shown instead of the found one."""

    __tablename__ = "own_covers"

    book_id: Mapped[int] = mapped_column(
        ForeignKey("books.id", ondelete="CASCADE"), primary_key=True
    )
    token: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    image: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
    media_type: Mapped[str] = mapped_column(String(20))

    book: Mapped["Book"] = relationship(back_populates="own_cover")


class Book(Base):
    __tablename__ = "books"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    # Nullable only for books created before accounts existed; they are adopted by the
    # first account that registers (see app/auth.py). Every query filters by owner.
    owner_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, default=None
    )
    title: Mapped[str] = mapped_column(String(255))
    author: Mapped[str] = mapped_column(String(255))
    # values_callable stores the enum *values* ("Sci-Fi") rather than names ("SCI_FI").
    genre: Mapped[Genre] = mapped_column(
        Enum(Genre, values_callable=lambda e: [m.value for m in e], validate_strings=True)
    )
    rating: Mapped[int | None] = mapped_column(default=None)
    is_read: Mapped[bool] = mapped_column(default=False)
    # "standalone" or "series"; None for books from before this was asked. series_name is
    # set exactly when it's "series" (see check_series in schemas.py).
    book_type: Mapped[str | None] = mapped_column(String(20), default=None)
    series_name: Mapped[str | None] = mapped_column(String(100), default=None)
    review: Mapped[str | None] = mapped_column(Text, default=None)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    # onupdate fires on ORM UPDATEs; the PUT endpoint also sets it explicitly.
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)
    tropes: Mapped[list[Trope]] = relationship(
        secondary=book_tropes, order_by=Trope.name, lazy="selectin"
    )
    # From the title and author, set below on every save.
    cover_key: Mapped[str | None] = mapped_column(String(64), index=True, default=None)
    cover: Mapped[Cover | None] = relationship(
        primaryjoin="foreign(Book.cover_key) == Cover.key", viewonly=True, lazy="selectin"
    )

    own_cover: Mapped[OwnCover | None] = relationship(
        back_populates="book", cascade="all, delete-orphan", lazy="selectin"
    )

    @property
    def cover_url(self) -> str | None:
        shown = self.own_cover or self.cover
        return f"/covers/{shown.token}" if shown and shown.token else None

    @property
    def cover_is_own(self) -> bool:
        return self.own_cover is not None

    @property
    def cover_pending(self) -> bool:
        return COVER_LOOKUP and self.cover is None and self.own_cover is None


@event.listens_for(Book, "before_insert")
@event.listens_for(Book, "before_update")
def _set_cover_key(_mapper: Any, _connection: Any, book: Book) -> None:
    book.cover_key = cover_key(book.title, book.author)
