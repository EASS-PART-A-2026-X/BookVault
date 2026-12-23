"""POST /ai/search: the only way in to the AI service.

The browser never calls the AI service. It asks here, and this module
1. checks the login and the question before anything is sent,
2. calls the AI service over HTTP, as the reader (their own session cookie),
3. validates the answer against our own schemas, and
4. loads the matching books from the database itself, only ever the reader's own.
So a wrong or misbehaving AI service can't put invented or someone else's books on screen.
"""

import logging
import os
from collections.abc import AsyncIterator
from typing import Any, TypeVar

import httpx2 as httpx
from fastapi import APIRouter, Cookie, Depends, HTTPException, status
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import SESSION_COOKIE, current_user
from app.database import get_db
from app.models import Book, User
from app.schemas import AiAnswer, AiSearchRequest, AiSearchResponse, BookRead, ErrorResponse

DEFAULT_AI_SERVICE_URL = "http://localhost:8100"
# Longer than the AI service's own limits (AI_TIMEOUT_SECONDS plus its backend calls), so it
# normally answers its own 504 first; shorter than nginx's 60s.
AI_SERVICE_TIMEOUT = httpx.Timeout(50.0, connect=5.0)

AI_UNAVAILABLE = "The AI service is unavailable right now. Try again, or use the filters."
AI_TIMEOUT = "The AI took too long to answer. Try again, or use the filters."
AI_BAD_ANSWER = "The AI service sent an answer Book Vault can't use. Try rephrasing it."

# The AI service's own errors, passed on with its user-facing message (see its README).
PASSED_ON = {
    status.HTTP_401_UNAUTHORIZED,
    status.HTTP_429_TOO_MANY_REQUESTS,
    status.HTTP_502_BAD_GATEWAY,
    status.HTTP_503_SERVICE_UNAVAILABLE,
    status.HTTP_504_GATEWAY_TIMEOUT,
}


def _error(description: str) -> dict[str, Any]:
    return {"model": ErrorResponse, "description": description}


SEARCH_ERRORS: dict[int | str, dict[str, Any]] = {
    401: _error("Not logged in"),
    429: _error("Too many AI searches: per minute, per day, or for everyone today"),
    502: _error("The AI provider failed, or the answer was unusable"),
    503: _error("AI not configured, or the AI service is unavailable"),
    504: _error(AI_TIMEOUT),
}

ModelT = TypeVar("ModelT", bound=BaseModel)

logger = logging.getLogger("bookvault.ai")
router = APIRouter(prefix="/ai", tags=["ai"])


def ai_service_url(value: str | None) -> str:
    """AI_SERVICE_URL, or the local default. A wrong value stops the app at startup."""
    url = (value or "").strip().rstrip("/") or DEFAULT_AI_SERVICE_URL
    if not url.startswith(("http://", "https://")):
        raise ValueError(f"AI_SERVICE_URL must start with http:// or https://, got {url!r}")
    return url


AI_SERVICE_URL = ai_service_url(os.getenv("AI_SERVICE_URL"))


async def get_ai_client() -> AsyncIterator[httpx.AsyncClient]:
    """Dependency, so tests can swap in a fake AI service. One client per request: it
    never keeps a cookie that could leak into another reader's search."""
    async with httpx.AsyncClient(base_url=AI_SERVICE_URL, timeout=AI_SERVICE_TIMEOUT) as client:
        yield client


def _parse(model: type[ModelT], response: httpx.Response) -> ModelT:
    """The body as `model`, or a 502: nothing unchecked gets past this point."""
    try:
        return model.model_validate_json(response.content)
    except ValidationError as exc:
        # Which fields, not their values: the answer may hold the reader's own words.
        fields = [".".join(map(str, error["loc"])) for error in exc.errors()]
        logger.warning("unusable AI answer (%s): %s", response.status_code, fields)
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, AI_BAD_ANSWER) from exc


async def _ask_ai_service(client: httpx.AsyncClient, question: str, session: str) -> AiAnswer:
    try:
        response = await client.post(
            "/search",
            json={"question": question},
            headers={"Cookie": f"{SESSION_COOKIE}={session}"},
        )
    except httpx.ConnectTimeout as exc:
        logger.warning("AI service unreachable: %s", type(exc).__name__)
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, AI_UNAVAILABLE) from exc
    except httpx.TimeoutException as exc:
        logger.warning("AI service timed out")
        raise HTTPException(status.HTTP_504_GATEWAY_TIMEOUT, AI_TIMEOUT) from exc
    except httpx.HTTPError as exc:
        logger.warning("AI service unreachable: %s", type(exc).__name__)
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, AI_UNAVAILABLE) from exc

    if response.status_code == status.HTTP_200_OK:
        return _parse(AiAnswer, response)
    if response.status_code in PASSED_ON:
        retry_after = response.headers.get("Retry-After")
        raise HTTPException(
            response.status_code,
            _parse(ErrorResponse, response).detail,
            headers={"Retry-After": retry_after} if retry_after else None,
        )
    logger.warning("AI service answered %s", response.status_code)
    raise HTTPException(status.HTTP_502_BAD_GATEWAY, AI_BAD_ANSWER)


def _own_books(db: Session, owner_id: int, ids: list[int]) -> list[BookRead]:
    """Those of `ids` that are this reader's books, fresh from the database."""
    query = select(Book).where(Book.owner_id == owner_id, Book.id.in_(ids)).order_by(Book.id)
    return [BookRead.model_validate(book) for book in db.scalars(query)]


@router.post(
    "/search",
    response_model=AiSearchResponse,
    responses=SEARCH_ERRORS,
    summary="Search your vault in plain English",
)
async def search(
    payload: AiSearchRequest,
    user: User = Depends(current_user),
    bv_session: str = Cookie(default="", include_in_schema=False),
    db: Session = Depends(get_db),
    client: httpx.AsyncClient = Depends(get_ai_client),
) -> AiSearchResponse:
    """Ask the AI service for a plan, check its answer, and return your matching books."""
    owner_id = user.id
    # Async, and with the database connection handed back first: the AI service calls this
    # API while we wait, so a waiting search must not hold a thread or connection it needs.
    await run_in_threadpool(db.close)
    answer = await _ask_ai_service(client, payload.question, bv_session)
    ids = [book.id for book in answer.books]
    books = await run_in_threadpool(_own_books, db, owner_id, ids)
    if len(books) != len(set(ids)):
        logger.warning("AI answer named %s books, %s are the reader's", len(set(ids)), len(books))
    return AiSearchResponse(plan=answer.plan, books=books)
