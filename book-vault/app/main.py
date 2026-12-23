"""FastAPI application: Personal Book Vault & Reading Tracker endpoints."""

import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any, Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import ColumnElement, func, or_, select, text
from sqlalchemy.exc import OperationalError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.ai import router as ai_router
from app.auth import UNAUTHORIZED_RESPONSE, current_user
from app.auth import router as auth_router
from app.avatars import router as avatars_router
from app.covers import background_lookup, set_own_cover, uploaded_image
from app.covers import router as covers_router
from app.covers import wake as wake_cover_lookup
from app.database import Base, engine, get_db
from app.migrations import migrate
from app.models import Book, Trope, User, book_tropes, utcnow
from app.schemas import (
    SERIES_MAX_LENGTH,
    TROPE_MAX_LENGTH,
    BookCreate,
    BookRead,
    BookType,
    BookUpdate,
    ErrorResponse,
    Genre,
    GenreStats,
    HealthResponse,
    RatingCount,
    ReadingStats,
    SeriesCount,
    TropeCount,
    normalize_trope,
)
from app.social import router as social_router

BOOK_NOT_FOUND = "Book not found"
DATABASE_UNAVAILABLE = "Database unavailable"

# Browser origins allowed to call the API (the Vite dev server by default).
DEFAULT_CORS_ORIGINS = "http://localhost:5173"

# Declared on every /books/{book_id} route so the 404 appears in the OpenAPI docs.
NOT_FOUND_RESPONSE: dict[int | str, dict[str, Any]] = {
    status.HTTP_404_NOT_FOUND: {"model": ErrorResponse, "description": BOOK_NOT_FOUND},
    **UNAUTHORIZED_RESPONSE,
}


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    # Create tables on startup (no-op if they already exist).
    Base.metadata.create_all(bind=engine)
    # Bring databases created by older versions up to date (e.g. books.owner_id).
    migrate(engine)
    with background_lookup():
        yield


app = FastAPI(
    title="Personal Book Vault & Reading Tracker",
    description="Track the books you own, what you've read, and how you rated them.",
    version="0.1.0",
    lifespan=lifespan,
)


def parse_cors_origins(value: str | None) -> list[str]:
    """Split a comma-separated CORS_ORIGINS value into a clean list of origins.

    Unset falls back to the default; an empty string means "allow no origins".
    """
    if value is None:
        value = DEFAULT_CORS_ORIGINS
    return [origin.strip().rstrip("/") for origin in value.split(",") if origin.strip()]


app.add_middleware(
    CORSMiddleware,
    allow_origins=parse_cors_origins(os.getenv("CORS_ORIGINS")),
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Content-Type"],
    # The session cookie must be sent on cross-origin calls from an allowed origin.
    allow_credentials=True,
)

app.include_router(covers_router)
app.include_router(avatars_router)
app.include_router(auth_router)
app.include_router(social_router)
app.include_router(ai_router)

logger = logging.getLogger("bookvault")


@app.exception_handler(OperationalError)
async def database_unavailable(_: Request, exc: OperationalError) -> JSONResponse:
    """The database can't be used (file missing or unreadable, disk full, locked...).
    Every endpoint answers a JSON 503 like /health does, instead of a bare 500."""
    logger.error("database unavailable: %s", exc.orig)
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE, content={"detail": DATABASE_UNAVAILABLE}
    )


BookSort = Literal["oldest", "newest", "title", "rating"]
BOOK_ORDER: dict[BookSort, tuple[ColumnElement[Any], ...]] = {
    "oldest": (Book.id.asc(),),
    "newest": (Book.id.desc(),),
    "title": (func.lower(Book.title).asc(), Book.id.asc()),
    # Unrated books go last.
    "rating": (Book.rating.desc().nulls_last(), func.lower(Book.title).asc(), Book.id.asc()),
}


def same_text(value: str) -> str:
    """ " The  HOBBIT " and "The Hobbit" count as the same title."""
    return " ".join(value.split()).casefold()


def series_names(db: Session, user: User) -> dict[str, int]:
    """Every spelling of the user's series -> how many books have it."""
    rows = db.execute(
        select(Book.series_name, func.count())
        .where(Book.owner_id == user.id, Book.series_name.is_not(None))
        .group_by(Book.series_name)
        .order_by(Book.series_name)
    )
    return {name: count for name, count in rows if name is not None}


def get_book_or_404(db: Session, book_id: int, user: User) -> Book:
    """Fetch one of the user's books, raising 404 if it doesn't exist or isn't theirs.
    Someone else's book is a 404 (not 403), so ids don't reveal other users' books."""
    book = db.get(Book, book_id)
    if book is None or book.owner_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=BOOK_NOT_FOUND)
    return book


def get_or_create_tropes(db: Session, names: list[str]) -> list[Trope]:
    """Return Trope rows for already-normalised names, creating missing ones."""
    if not names:
        return []
    existing = {t.name: t for t in db.scalars(select(Trope).where(Trope.name.in_(names)))}
    tropes = []
    for name in names:
        trope = existing.get(name)
        if trope is None:
            trope = Trope(name=name)
            db.add(trope)
            existing[name] = trope
        tropes.append(trope)
    return tropes


@app.get(
    "/health",
    response_model=HealthResponse,
    responses={status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ErrorResponse}},
)
def health(db: Session = Depends(get_db)) -> HealthResponse:
    """Liveness + readiness: 200 only if the database answers a trivial query."""
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=DATABASE_UNAVAILABLE
        ) from exc
    return HealthResponse(status="ok")


@app.post(
    "/books",
    response_model=BookRead,
    status_code=status.HTTP_201_CREATED,
    responses=UNAUTHORIZED_RESPONSE,
)
def create_book(
    payload: BookCreate,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> Book:
    book = Book(**payload.model_dump(exclude={"tropes"}), owner_id=user.id)
    book.tropes = get_or_create_tropes(db, payload.tropes)
    db.add(book)
    db.commit()
    db.refresh(book)
    wake_cover_lookup()
    return book


@app.get("/books", response_model=list[BookRead], responses=UNAUTHORIZED_RESPONSE)
def list_books(
    genre: Genre | None = None,
    is_read: bool | None = None,
    min_rating: int | None = Query(default=None, ge=1, le=5),
    trope: str | None = Query(
        default=None,
        min_length=1,
        max_length=TROPE_MAX_LENGTH,
        description="Only books with this trope (case-insensitive).",
    ),
    book_type: BookType | None = Query(
        default=None, description="Only stand-alone books, or only books in a series."
    ),
    series: str | None = Query(
        default=None,
        min_length=1,
        max_length=SERIES_MAX_LENGTH,
        description="Only books in this series (case-insensitive).",
    ),
    q: str | None = Query(
        default=None,
        max_length=100,
        description="Words to find in the title or author (case-insensitive, all must match).",
    ),
    sort: BookSort = Query(
        default="oldest", description="`oldest` / `newest` added, `title` A-Z, `rating` best first."
    ),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[Book]:
    """List your books, optionally filtered and sorted. Filters combine with AND."""
    query = select(Book).where(Book.owner_id == user.id).order_by(*BOOK_ORDER[sort])
    for word in (q or "").split():
        query = query.where(
            or_(
                Book.title.icontains(word, autoescape=True),
                Book.author.icontains(word, autoescape=True),
            )
        )
    if genre is not None:
        query = query.where(Book.genre == genre)
    if is_read is not None:
        query = query.where(Book.is_read == is_read)
    if min_rating is not None:
        # In SQL, NULL >= n is never true, so unrated books are excluded here.
        query = query.where(Book.rating >= min_rating)
    if trope is not None:
        query = query.where(Book.tropes.any(Trope.name == normalize_trope(trope)))
    if book_type is not None:
        query = query.where(Book.book_type == book_type)
    if series is not None:
        # Compared in Python: SQLite only ignores case for English letters.
        spellings = [n for n in series_names(db, user) if same_text(n) == same_text(series)]
        query = query.where(Book.series_name.in_(spellings))
    return list(db.scalars(query))


# Before /books/{book_id}, which would otherwise read "duplicates" as an id.
@app.get("/books/stats", response_model=ReadingStats, responses=UNAUTHORIZED_RESPONSE)
def reading_stats(
    user: User = Depends(current_user), db: Session = Depends(get_db)
) -> ReadingStats:
    """Your books in numbers: how many, how many read, by genre and by rating."""
    mine = Book.owner_id == user.id
    read = func.count().filter(Book.is_read)
    average = func.avg(Book.rating)
    by_genre = db.execute(
        select(Book.genre, func.count(), read, average).where(mine).group_by(Book.genre)
    ).all()
    by_rating: dict[int, int] = {
        rating: count
        for rating, count in db.execute(
            select(Book.rating, func.count())
            .where(mine, Book.rating.is_not(None))
            .group_by(Book.rating)
        )
    }
    rated = sum(by_rating.values())
    # Most read first, then better rated, then by name so ties don't jump around.
    favorites = sorted(
        (row for row in by_genre if row[2] > 0), key=lambda r: (-r[2], -(r[3] or 0), r[0].value)
    )
    return ReadingStats(
        books=sum(row[1] for row in by_genre),
        read=sum(row[2] for row in by_genre),
        average_rating=(
            round(sum(r * n for r, n in by_rating.items()) / rated, 1) if rated else None
        ),
        favorite_genre=favorites[0][0] if favorites else None,
        genres=[
            GenreStats(genre=genre, books=books, read=done)
            for genre, books, done, _ in sorted(by_genre, key=lambda r: (-r[1], r[0].value))
        ],
        ratings=[RatingCount(rating=r, books=by_rating.get(r, 0)) for r in range(5, 0, -1)],
    )


@app.get("/books/duplicates", response_model=list[BookRead], responses=UNAUTHORIZED_RESPONSE)
def find_duplicates(
    title: str = Query(min_length=1, max_length=255),
    author: str = Query(min_length=1, max_length=255),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[Book]:
    """Your books with this title and author, ignoring case and extra spaces. The app asks
    before adding one, to warn you. Adding it anyway is allowed: people own two copies."""
    wanted = (same_text(title), same_text(author))
    books = db.scalars(select(Book).where(Book.owner_id == user.id).order_by(Book.id))
    return [book for book in books if (same_text(book.title), same_text(book.author)) == wanted]


@app.get("/tropes", response_model=list[TropeCount], responses=UNAUTHORIZED_RESPONSE)
def list_tropes(
    user: User = Depends(current_user), db: Session = Depends(get_db)
) -> list[TropeCount]:
    """Every trope on at least one of your books, with its book count, sorted by name."""
    rows = db.execute(
        select(Trope.name, func.count(book_tropes.c.book_id))
        .join(book_tropes, book_tropes.c.trope_id == Trope.id)
        .join(Book, Book.id == book_tropes.c.book_id)
        .where(Book.owner_id == user.id)
        .group_by(Trope.id)
        .order_by(Trope.name)
    )
    return [TropeCount(name=name, book_count=count) for name, count in rows]


@app.get("/series", response_model=list[SeriesCount], responses=UNAUTHORIZED_RESPONSE)
def list_series(
    user: User = Depends(current_user), db: Session = Depends(get_db)
) -> list[SeriesCount]:
    """Your series with their book counts, sorted by name. "dune" and "Dune" are one series,
    shown in the spelling most of its books use."""
    groups: dict[str, dict[str, int]] = {}
    for name, count in series_names(db, user).items():
        groups.setdefault(same_text(name), {})[name] = count
    return [
        SeriesCount(name=max(names, key=lambda n: names[n]), book_count=sum(names.values()))
        for _, names in sorted(groups.items())
    ]


@app.get("/books/{book_id}", response_model=BookRead, responses=NOT_FOUND_RESPONSE)
def get_book(
    book_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> Book:
    return get_book_or_404(db, book_id, user)


@app.put("/books/{book_id}", response_model=BookRead, responses=NOT_FOUND_RESPONSE)
def update_book(
    book_id: int,
    payload: BookUpdate,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> Book:
    """Partially update a book: only fields present in the request body change."""
    book = get_book_or_404(db, book_id, user)
    changes = payload.model_dump(exclude_unset=True)
    if "tropes" in changes:
        book.tropes = get_or_create_tropes(db, changes.pop("tropes"))
    if "book_type" in changes:
        changes["series_name"] = payload.series_name
    else:
        changes.pop("series_name", None)  # a lone null changes nothing
    for field, value in changes.items():
        setattr(book, field, value)
    # Set explicitly so an empty body `{}` still counts as an update.
    book.updated_at = utcnow()
    db.commit()
    db.refresh(book)
    wake_cover_lookup()
    return book


@app.delete(
    "/books/{book_id}", status_code=status.HTTP_204_NO_CONTENT, responses=NOT_FOUND_RESPONSE
)
def delete_book(
    book_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> Response:
    book = get_book_or_404(db, book_id, user)
    db.delete(book)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.put(
    "/books/{book_id}/cover",
    response_model=BookRead,
    responses={
        **NOT_FOUND_RESPONSE,
        status.HTTP_413_CONTENT_TOO_LARGE: {"model": ErrorResponse},
        status.HTTP_415_UNSUPPORTED_MEDIA_TYPE: {"model": ErrorResponse},
    },
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {"image/*": {"schema": {"type": "string", "format": "binary"}}},
        }
    },
)
def upload_cover(
    book_id: int,
    user: User = Depends(current_user),
    image: tuple[bytes, str] = Depends(uploaded_image),
    db: Session = Depends(get_db),
) -> Book:
    """Use your own picture (the request body, at most 1 MB) as this book's cover."""
    book = get_book_or_404(db, book_id, user)
    set_own_cover(book, image)
    db.commit()
    db.refresh(book)
    return book


@app.delete("/books/{book_id}/cover", response_model=BookRead, responses=NOT_FOUND_RESPONSE)
def remove_cover(
    book_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> Book:
    """Remove your own picture; the found cover, if any, shows again."""
    book = get_book_or_404(db, book_id, user)
    book.own_cover = None
    db.commit()
    db.refresh(book)
    return book
