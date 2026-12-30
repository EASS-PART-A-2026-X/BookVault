"""POST /ai/search: the backend is the only way in to the AI service.

The AI service is an httpx MockTransport: no test touches the network. The real pair is
covered by the Playwright flow and scripts/smoke-test.sh.
"""

import json
from collections.abc import AsyncIterator, Callable, Iterator
from pathlib import Path
from typing import Any

import httpx2 as httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.ai import (
    AI_BAD_ANSWER,
    AI_TIMEOUT,
    AI_UNAVAILABLE,
    DEFAULT_AI_SERVICE_URL,
    ai_service_url,
    get_ai_client,
)
from app.database import Base, get_db
from app.main import app
from app.schemas import QUESTION_MAX_LENGTH

PLAN = {
    "genre": "Fantasy",
    "read_status": "unread",
    "min_rating": None,
    "trope": "found family",
    "book_type": None,
    "series": None,
    "text": None,
    "explanation": "Unread fantasy tagged found family.",
}
QUESTION = {"question": "unread fantasy with found family"}


class FakeAi:
    """Stands in for the AI service. Set `reply` to a response, an error or a function."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.reply: httpx.Response | Exception | Callable[[], httpx.Response] = self.answer([])

    @staticmethod
    def answer(ids: list[Any], **plan: Any) -> httpx.Response:
        return httpx.Response(200, json={"plan": PLAN | plan, "books": [{"id": i} for i in ids]})

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply() if callable(self.reply) else self.reply


@pytest.fixture
def ai(client: TestClient) -> Iterator[FakeAi]:
    fake = FakeAi()

    async def fake_client() -> AsyncIterator[httpx.AsyncClient]:
        transport = httpx.MockTransport(fake)
        async with httpx.AsyncClient(base_url="http://ai.test", transport=transport) as http:
            yield http

    app.dependency_overrides[get_ai_client] = fake_client
    yield fake
    app.dependency_overrides.pop(get_ai_client, None)


def add_book(client: TestClient, title: str) -> int:
    body = {"title": title, "author": "A", "genre": "Fantasy", "tropes": ["found family"]}
    response = client.post("/books", json=body)
    assert response.status_code == 201
    return response.json()["id"]


# ------------------------------------------------------------------ Success


def test_returns_the_plan_and_the_matching_books(client: TestClient, ai: FakeAi) -> None:
    wanted = add_book(client, "Legends & Lattes")
    add_book(client, "Another Book")
    ai.reply = ai.answer([wanted])

    response = client.post("/ai/search", json=QUESTION)

    assert response.status_code == 200
    assert response.json() == {"plan": PLAN, "books": [client.get(f"/books/{wanted}").json()]}


def test_calls_the_ai_service_as_the_reader(client: TestClient, ai: FakeAi) -> None:
    client.cookies.set("unrelated", "secret")
    client.post("/ai/search", json={"question": "  cozy books  "})

    [request] = ai.requests
    assert (request.method, str(request.url)) == ("POST", "http://ai.test/search")
    assert json.loads(request.content) == {"question": "cozy books"}
    # Only the session is forwarded, nothing else the browser sent.
    assert request.headers["cookie"] == f"bv_session={client.cookies['bv_session']}"


# ------------------------------------------------- The answer is not trusted


def test_never_returns_another_readers_book(
    client: TestClient, make_client: Callable[[str], TestClient], ai: FakeAi
) -> None:
    mine = add_book(client, "Mine")
    theirs = add_book(make_client("someone"), "Private")
    ai.reply = ai.answer([theirs, mine, 9999])

    books = client.post("/ai/search", json=QUESTION).json()["books"]

    assert [book["title"] for book in books] == ["Mine"]


def test_book_details_come_from_our_database(client: TestClient, ai: FakeAi) -> None:
    book_id = add_book(client, "Real Title")
    fake_book = {"id": book_id, "title": "Invented", "rating": 5}
    ai.reply = httpx.Response(200, json={"plan": PLAN, "books": [fake_book]})

    [book] = client.post("/ai/search", json=QUESTION).json()["books"]

    assert (book["title"], book["rating"]) == ("Real Title", None)


@pytest.mark.parametrize(
    "reply",
    [
        FakeAi.answer([], genre="Poetry"),
        FakeAi.answer([], min_rating=6),
        FakeAi.answer([], read_status="maybe"),
        FakeAi.answer([], book_type="trilogy"),
        FakeAi.answer([], trope="x" * 51),
        FakeAi.answer([], explanation=None),
        FakeAi.answer(["one"]),
        httpx.Response(200, json={"books": []}),
        httpx.Response(200, text="<html>not json</html>"),
        httpx.Response(502, text="<html>Bad gateway</html>"),
        httpx.Response(500, json={"detail": "Internal details"}),
        httpx.Response(422, json={"detail": []}),
        httpx.Response(307, headers={"Location": "http://elsewhere.test"}),
    ],
)
def test_unusable_answer_is_a_502(client: TestClient, ai: FakeAi, reply: httpx.Response) -> None:
    ai.reply = reply
    response = client.post("/ai/search", json=QUESTION)
    assert (response.status_code, response.json()) == (502, {"detail": AI_BAD_ANSWER})


# ------------------------------------------- Rejected before the AI is asked


def test_needs_a_login(anon_client: TestClient, ai: FakeAi) -> None:
    anon_client.cookies.clear()
    response = anon_client.post("/ai/search", json=QUESTION)
    assert response.status_code == 401
    assert ai.requests == []


@pytest.mark.parametrize("body", [{}, {"question": "   "}, {"question": "x" * 301}])
def test_invalid_question_is_a_422(client: TestClient, ai: FakeAi, body: dict[str, str]) -> None:
    assert QUESTION_MAX_LENGTH == 300
    assert client.post("/ai/search", json=body).status_code == 422
    assert ai.requests == []


# ----------------------------------------------------------------- Failures


@pytest.mark.parametrize("status", [401, 429, 502, 503, 504])
def test_the_ai_services_own_errors_are_passed_on(
    client: TestClient, ai: FakeAi, status: int
) -> None:
    ai.reply = httpx.Response(status, json={"detail": "A message for the reader."})
    response = client.post("/ai/search", json=QUESTION)
    assert response.status_code == status
    assert response.json() == {"detail": "A message for the reader."}
    assert "retry-after" not in response.headers


def test_a_search_limit_keeps_retry_after(client: TestClient, ai: FakeAi) -> None:
    ai.reply = httpx.Response(429, json={"detail": "Too fast"}, headers={"Retry-After": "42"})
    response = client.post("/ai/search", json=QUESTION)
    assert (response.status_code, response.headers["retry-after"]) == (429, "42")


@pytest.mark.parametrize(
    ("error", "status", "message"),
    [
        (httpx.ConnectError("refused"), 503, AI_UNAVAILABLE),
        (httpx.ConnectTimeout("no route"), 503, AI_UNAVAILABLE),
        (httpx.RemoteProtocolError("dropped"), 503, AI_UNAVAILABLE),
        (httpx.ReadTimeout("slow"), 504, AI_TIMEOUT),
    ],
)
def test_ai_service_down_or_slow(
    client: TestClient, ai: FakeAi, error: Exception, status: int, message: str
) -> None:
    ai.reply = error
    response = client.post("/ai/search", json=QUESTION)
    assert (response.status_code, response.json()) == (status, {"detail": message})
    assert client.get("/books").status_code == 200  # the rest keeps working


def test_waiting_for_the_ai_holds_no_database_connection(
    client: TestClient, ai: FakeAi, tmp_path: Path
) -> None:
    """The AI service calls this API back during a search. If waiting searches kept their
    connections, enough of them at once would lock each other out until they timed out."""
    engine = create_engine(
        f"sqlite:///{tmp_path / 'one.db'}",
        connect_args={"check_same_thread": False},
        pool_size=1,
        max_overflow=0,
        pool_timeout=1,
    )
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def one_connection_db() -> Iterator[Session]:
        with sessions() as db:
            yield db

    app.dependency_overrides[get_db] = one_connection_db
    account = {"username": "solo", "email": "solo@example.com", "password": "long enough"}
    assert client.post("/auth/register", json=account).status_code == 201

    def use_the_only_connection() -> httpx.Response:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return ai.answer([])

    ai.reply = use_the_only_connection
    assert client.post("/ai/search", json=QUESTION).status_code == 200
    engine.dispose()


# ----------------------------------------------------------------- Settings


def test_ai_service_url() -> None:
    assert ai_service_url(None) == ai_service_url("  ") == DEFAULT_AI_SERVICE_URL
    assert ai_service_url("http://ai-service:8100/") == "http://ai-service:8100"
    with pytest.raises(ValueError, match="AI_SERVICE_URL must start with"):
        ai_service_url("ai-service:8100")


@pytest.mark.anyio
async def test_the_real_client_points_at_the_ai_service() -> None:
    async for client in get_ai_client():
        assert str(client.base_url).rstrip("/") == DEFAULT_AI_SERVICE_URL
        assert client.timeout.read == 50.0


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def test_errors_documented_in_openapi(client: TestClient) -> None:
    responses = client.get("/openapi.json").json()["paths"]["/ai/search"]["post"]["responses"]
    assert {"200", "401", "422", "429", "502", "503", "504"} <= set(responses)
