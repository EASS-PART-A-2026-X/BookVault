"""Book covers: found on the internet once, stored, and served by us.

A cover must be in the language of the title the reader typed, so the title is matched as
written, never translated:
- First the book's article in the Wikipedia of that language (Hebrew, Russian, Arabic, or
  English for Latin letters), which shows a local edition.
- Then the Open Library edition with exactly this title, if its language is known and fits
  (a Spanish title isn't in the English Wikipedia, and gets its Spanish edition here).
No cover is better than a wrong one, so the title and the author must both fit, and the
article must be about a book (not its film).

One background thread does the looking up, slowly and one book at a time (the sites ask for
that), so adding or listing books never waits for them. Only the title and author are sent.
The browser gets the picture from GET /covers/{token}; it never contacts those sites.
COVER_LOOKUP=false switches all of this off.

Wikipedia only allows programs that say how to reach whoever runs them, so it is used only
when COVER_CONTACT (a web address or email, sent with every request) is set.
"""

import json
import logging
import os
import re
import secrets
import threading
import unicodedata
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from difflib import SequenceMatcher
from typing import Any
from urllib.parse import unquote, urlsplit

import httpx2 as httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session, undefer

from app.auth import UNAUTHORIZED_RESPONSE, current_user
from app.cover_key import normalize
from app.database import SessionLocal, get_db
from app.models import COVER_LOOKUP, Book, Cover, OwnCover, User
from app.schemas import ErrorResponse
from app.social import can_view_books

logger = logging.getLogger("bookvault.covers")

CONTACT = os.getenv("COVER_CONTACT", "").strip()

MAX_IMAGE_BYTES = 1_000_000
PAUSE_SECONDS = 1.0  # between books, to be polite
IDLE_SECONDS = 60.0
NOT_FOUND_RETRY = timedelta(days=30)
FAILED_RETRY = timedelta(minutes=15)

# The only places we ever connect to, redirects included (Open Library's pictures live at
# archive.org), so nothing in an answer can point the server somewhere else.
ALLOWED_HOSTS = ("wikipedia.org", "wikimedia.org", "openlibrary.org", "archive.org")

NO_CONTACT = "BookCoverLookup/1.0"

# How an article says "this is a book" in its first words.
BOOK_WORDS = {
    "he": r"ספר|רומן|נובלה|סיפור|ממואר|מחזה|קובץ|אוטוביוגרפיה|ביוגרפיה|טרילוגי",
    "ru": r"книг|роман|повесть|рассказ|пьеса|поэма|сборник|трилоги",
    "ar": r"كتاب|رواية|قصة|مسرحية",
    "en": r"\b(book|novel|novella|memoir|play|trilogy|autobiography|biography|short stor)",
}
FILM_WORDS = {
    "he": r"^\s*(סרט|סדרת (טלוויזיה|סרטים|משחק)|מיני[- ]סדר|טרילוגיית סרט|מחזמר)",
    "ru": r"фильм|сериал|мультфильм|игра",
    "ar": r"فيلم|مسلسل",
    "en": r"\b(film|movie|series of films|television|tv series|miniseries|video game|musical)\b",
}
# Open Library's codes for the languages a title in these letters can be in.
LIBRARY_CODES = {
    "he": {"heb"},
    "ru": {"rus"},
    "ar": {"ara"},
    "en": {
        "eng",
        "spa",
        "fre",
        "ger",
        "ita",
        "por",
        "dut",
        "swe",
        "dan",
        "nor",
        "fin",
        "pol",
        "cze",
        "hun",
        "rum",
        "tur",
        "cat",
        "hrv",
        "slv",
        "slo",
        "est",
        "lav",
        "lit",
        "ice",
        "gle",
        "wel",
        "lat",
        "ind",
        "vie",
    },
}
# A picture's own description says when it's a foreign edition ("כריכת הספר בצרפתית").
FOREIGN_EDITION = {
    "he": r"ב(אנגלית|צרפתית|גרמנית|ספרדית|איטלקית|רוסית|יפנית|פורטוגזית|שוודית|נורווגית|לועזית)",
    "ru": r"в мире|английск|англоязычн|оригинальн",
    "ar": r"الإنجليزية|الفرنسية|الأصلية",
}
SCRIPTS = (("he", "HEBREW"), ("ru", "CYRILLIC"), ("ar", "ARABIC"))


# ------------------------------------------------------------------ Comparing names


def script_of(text: str) -> str | None:
    """ "he", "ru" or "ar" from the letters used; "en" for Latin letters; None without any."""
    for char in text:
        if char.isalpha():
            name = unicodedata.name(char, "")
            return next((lang for lang, script in SCRIPTS if name.startswith(script)), "en")
    return None


def language_of(title: str, author: str) -> str:
    """A title like "1984" has no letters, so there the author's name decides."""
    return script_of(title) or script_of(author) or "en"


def same_title(wanted: str, found: str) -> bool:
    a, b = normalize(wanted), normalize(found)
    if script_of(wanted) == "he":
        # אישה / אשה: Hebrew spells the same word with or without these letters.
        a, b = (re.sub("[יו]", "", x) for x in (a, b))
    else:
        # "the fourth wing" / "Fourth Wing": easy to add or forget.
        a, b = (re.sub("^(the|a|an) (?=.)", "", x) for x in (a, b))
    return bool(a) and a == b


def mentions_author(author: str, text: str) -> bool:
    """Is one of the author's names (last name first) in the text, give or take a letter?"""
    names = [n for n in normalize(author).split() if len(n) > 2] or normalize(author).split()
    if not names:
        return False
    words = normalize(text).split()
    return any(SequenceMatcher(None, names[-1], word).ratio() >= 0.8 for word in words)


# ------------------------------------------------------------------ Looking up


def _check_host(request: httpx.Request) -> None:
    host = request.url.host
    if request.url.scheme != "https" or not any(
        host == allowed or host.endswith(f".{allowed}") for allowed in ALLOWED_HOSTS
    ):
        raise httpx.RequestError(f"not an allowed address: {host}", request=request)


def make_client(
    transport: httpx.BaseTransport | None = None, contact: str = CONTACT
) -> httpx.Client:
    return httpx.Client(
        transport=transport,
        timeout=15,
        follow_redirects=True,
        headers={"User-Agent": f"BookCoverLookup/1.0 ({contact})" if contact else NO_CONTACT},
        event_hooks={"request": [_check_host]},
    )


def _get_json(client: httpx.Client, url: str, params: dict[str, Any]) -> dict[str, Any]:
    response = client.get(url, params=params)
    response.raise_for_status()
    data = response.json()
    return data if isinstance(data, dict) else {}


def _is_foreign_edition(client: httpx.Client, lang: str, picture: str) -> bool:
    if lang not in FOREIGN_EDITION:
        return False
    parts = unquote(urlsplit(picture).path).split("/")
    name = parts[-2] if "thumb" in parts else parts[-1]
    data = _get_json(
        client,
        f"https://{lang}.wikipedia.org/w/api.php",
        {
            "action": "query",
            "format": "json",
            "formatversion": 2,
            "titles": f"File:{name}",
            "prop": "revisions",
            "rvprop": "content",
            "rvslots": "main",
        },
    )
    return bool(re.search(FOREIGN_EDITION[lang], json.dumps(data, ensure_ascii=False)))


def _wikipedia(client: httpx.Client, lang: str, title: str, author: str) -> str | None:
    """The picture of the book's article. Only pictures uploaded to this language's own
    Wikipedia: those are covers of local editions. The shared ones (Commons) are usually the
    original edition or a drawing."""
    for query in (title, f"{title} {author}"):
        data = _get_json(
            client,
            f"https://{lang}.wikipedia.org/w/api.php",
            {
                "action": "query",
                "format": "json",
                "generator": "search",
                "gsrsearch": query,
                "gsrlimit": 8,
                "prop": "pageimages|description|extracts",
                "piprop": "thumbnail",
                "pithumbsize": 330,
                "pilicense": "any",
                "pilimit": 8,
                "exintro": 1,
                "explaintext": 1,
                "exchars": 400,
                "exlimit": 8,
            },
        )
        pages = data.get("query", {}).get("pages", {}).values()
        for page in sorted(pages, key=lambda p: p.get("index", 0)):
            # "1984 (ספר)": the part in brackets only tells articles apart.
            name, _, bracket = page.get("title", "").partition(" (")
            about, intro = page.get("description") or "", page.get("extract") or ""
            kind = about or intro[:200]
            picture = (page.get("thumbnail") or {}).get("source", "")
            if (
                same_title(title, name)
                and not re.search(FILM_WORDS[lang], f"{bracket}\n{about}", re.I | re.M)
                and re.search(BOOK_WORDS[lang], f"{kind} {bracket}", re.I)
                and (
                    mentions_author(author, f"{about} {intro}")
                    # "J.K. Rowling" typed for a Hebrew title can't be found in Hebrew text.
                    or script_of(author) != lang
                )
                and f"/wikipedia/{lang}/" in urlsplit(picture).path
                and not _is_foreign_edition(client, lang, picture)
            ):
                return str(picture)
    return None


def _open_library(client: httpx.Client, lang: str, title: str, author: str) -> str | None:
    """The cover of the edition with this exact title (so a Spanish title gets a Spanish one).
    Its language must be stated: translations are often filed under the English title."""
    data = _get_json(
        client,
        "https://openlibrary.org/search.json",
        {
            "title": title,
            "author": author,
            "limit": 5,
            # Without the keys it leaves the editions out.
            "fields": "key,title,author_name,editions,editions.key,editions.title,"
            "editions.cover_i,editions.language",
            "lang": lang,
        },
    )
    for work in data.get("docs", []):
        if not mentions_author(author, " ".join(work.get("author_name") or [])):
            continue
        for edition in work.get("editions", {}).get("docs", []):
            cover_id = edition.get("cover_i")
            languages = edition.get("language") or []
            if (
                len(languages) == 1
                and languages[0] in LIBRARY_CODES[lang]
                and same_title(title, edition.get("title", ""))
                and isinstance(cover_id, int)
            ):
                return f"https://covers.openlibrary.org/b/id/{cover_id}-M.jpg?default=false"
    return None


def image_type(data: bytes) -> str | None:
    """From the bytes, not from what the site says. SVG is left out: it can hold scripts."""
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def _download(client: httpx.Client, url: str) -> tuple[bytes, str] | None:
    with client.stream("GET", url) as response:
        if response.status_code == status.HTTP_404_NOT_FOUND:
            return None
        response.raise_for_status()
        data = b""
        for chunk in response.iter_bytes():
            data += chunk
            if len(data) > MAX_IMAGE_BYTES:
                return None
    media_type = image_type(data)
    return (data, media_type) if media_type else None


def find_cover(client: httpx.Client, title: str, author: str) -> tuple[bytes, str] | None:
    """(picture, type), or None if there's no fitting one. Raises httpx.HTTPError when a site
    can't be reached and the others had nothing: that's "ask again later", not "no cover"."""
    lang = language_of(title, author)
    sources: list[Callable[[], str | None]] = [
        lambda: _open_library(client, lang, title, author),
    ]
    if client.headers["User-Agent"] != NO_CONTACT:
        sources.insert(0, lambda: _wikipedia(client, lang, title, author))
    problem: httpx.HTTPError | None = None
    for source in sources:
        try:
            url = source()
            found = _download(client, url) if url else None
        except httpx.HTTPError as exc:
            problem = exc
            continue
        if found:
            return found
    if problem:
        raise problem
    return None


# ------------------------------------------------------------------ The background thread


def _now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def look_up_next(session_factory: Callable[[], Session], client: httpx.Client) -> bool:
    """Look up one book that has no cover yet and store the answer. False: nothing to do."""
    with session_factory() as db:
        # Covers of books nobody has any more (also after an account is deleted).
        db.execute(delete(Cover).where(Cover.key.not_in(select(Book.cover_key))))
        db.commit()
        book = db.scalar(
            select(Book)
            .outerjoin(Cover, Cover.key == Book.cover_key)
            .where(or_(Cover.id.is_(None), Cover.retry_at <= _now()))
            .order_by(Cover.id.is_not(None), Book.id.desc())  # new books first
            .limit(1)
        )
        if book is None:
            return False
        key, title, author = book.cover_key, book.title, book.author

    # No database connection is held while waiting for the internet.
    image: tuple[bytes, str] | None = None
    wait = NOT_FOUND_RETRY
    try:
        image = find_cover(client, title, author)
    except Exception as exc:  # noqa: BLE001 - whatever goes wrong, move on to the next book
        logger.warning("cover lookup failed: %s", type(exc).__name__)
        wait = FAILED_RETRY

    with session_factory() as db:
        cover = db.scalar(select(Cover).where(Cover.key == key)) or Cover(key=key)
        if image:
            cover.image, cover.media_type = image
            cover.token, cover.retry_at = secrets.token_urlsafe(16), None
        else:
            cover.retry_at = _now() + wait
        db.add(cover)
        db.commit()
    return True


_wake = threading.Event()


def wake() -> None:
    """A book was added or renamed: look now instead of at the next round."""
    _wake.set()


def _run(stop: threading.Event) -> None:
    with make_client() as client:
        while not stop.is_set():
            _wake.clear()
            try:
                while look_up_next(SessionLocal, client) and not stop.wait(PAUSE_SECONDS):
                    pass
            except Exception:  # noqa: BLE001 - e.g. the database is busy; try next round
                logger.exception("cover lookup stopped; trying again soon")
            _wake.wait(IDLE_SECONDS)


@contextmanager
def background_lookup() -> Iterator[None]:
    """Runs the thread while the app runs."""
    if not COVER_LOOKUP:
        yield
        return
    stop = threading.Event()
    thread = threading.Thread(target=_run, args=(stop,), name="covers", daemon=True)
    thread.start()
    try:
        yield
    finally:
        stop.set()
        wake()
        thread.join(timeout=2)


# ------------------------------------------------------------------ Serving them

COVER_NOT_FOUND = "Cover not found"
COVER_TOO_BIG = "The picture is too big (at most 1 MB)"
COVER_NOT_AN_IMAGE = "Send a JPG, PNG, GIF or WebP picture"
router = APIRouter(tags=["covers"])


@router.get(
    "/covers/{token}",
    response_class=Response,
    responses={
        200: {"content": {"image/*": {}}},
        **UNAUTHORIZED_RESPONSE,
        404: {"model": ErrorResponse, "description": COVER_NOT_FOUND},
    },
)
def get_cover(
    token: str, viewer: User = Depends(current_user), db: Session = Depends(get_db)
) -> Response:
    """A cover picture. The address is random and comes with a book you may see, so it can't
    be used to find out which books other people have. A reader's own picture is only for
    those who may see their books right now."""
    cover: Cover | OwnCover | None = db.scalar(
        select(Cover).where(Cover.token == token).options(undefer(Cover.image))
    )
    if cover is None:
        own = db.scalar(
            select(OwnCover).where(OwnCover.token == token).options(undefer(OwnCover.image))
        )
        owner = db.get(User, own.book.owner_id) if own else None
        if owner and can_view_books(db, viewer, owner):
            cover = own
    if cover is None or cover.image is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=COVER_NOT_FOUND)
    return image_response(cover.image, cover.media_type)


def image_response(image: bytes, media_type: str | None) -> Response:
    """A stored picture. Its address changes with it, so browsers may keep it."""
    return Response(
        image,
        media_type=media_type,
        headers={
            "Cache-Control": "private, max-age=2592000, immutable",
            "X-Content-Type-Options": "nosniff",
        },
    )


async def uploaded_image(request: Request, _: User = Depends(current_user)) -> tuple[bytes, str]:
    """Dependency: the request body as (picture, type). Stops reading when it gets too big."""
    data = b""
    async for chunk in request.stream():
        data += chunk
        if len(data) > MAX_IMAGE_BYTES:
            raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, detail=COVER_TOO_BIG)
    media_type = image_type(data)
    if media_type is None:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail=COVER_NOT_AN_IMAGE)
    return data, media_type


def set_own_cover(book: Book, image: tuple[bytes, str]) -> None:
    own = book.own_cover or OwnCover()
    own.image, own.media_type = image
    own.token = secrets.token_urlsafe(16)  # a new address, so no browser shows the old one
    book.own_cover = own
