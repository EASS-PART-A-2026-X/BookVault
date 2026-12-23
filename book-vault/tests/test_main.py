"""API tests for the Book Vault: CRUD, filters, validation, 404s, health, CORS, persistence."""

import importlib
import os
from collections.abc import Callable, Generator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker

import app.main as main_module
from app.database import DEFAULT_DATABASE_URL, Base, ensure_sqlite_dir, get_db
from app.main import DEFAULT_CORS_ORIGINS, app, parse_cors_origins

VALID_BOOK: dict[str, Any] = {
    "title": "Dune",
    "author": "Frank Herbert",
    "genre": "Sci-Fi",
    "rating": 5,
    "is_read": True,
    "review": "A classic.",
}

MISSING_ID = 9999


def create_book(client: TestClient, **overrides: Any) -> dict[str, Any]:
    """POST a valid book (with optional field overrides) and return the JSON body."""
    response = client.post("/books", json={**VALID_BOOK, **overrides})
    assert response.status_code == 201, response.text
    return response.json()


def titles(response: Any) -> list[str]:
    return [book["title"] for book in response.json()]


# --------------------------------------------------------------------------- CRUD


def test_create_book_returns_201_with_generated_fields(client: TestClient) -> None:
    book = create_book(client)
    assert book["id"] > 0
    assert {k: book[k] for k in VALID_BOOK} == VALID_BOOK
    assert book["created_at"] and book["updated_at"]


def test_create_book_applies_defaults_and_strips_whitespace(client: TestClient) -> None:
    response = client.post(
        "/books", json={"title": "  Gone Girl  ", "author": " Gillian Flynn ", "genre": "Thriller"}
    )
    assert response.status_code == 201
    book = response.json()
    assert book["title"] == "Gone Girl"
    assert book["author"] == "Gillian Flynn"
    assert book["rating"] is None
    assert book["is_read"] is False
    assert book["review"] is None


def test_rating_and_review_allowed_when_unread(client: TestClient) -> None:
    book = create_book(client, is_read=False, rating=2, review="Gave up halfway.")
    assert book["is_read"] is False
    assert book["rating"] == 2
    assert book["review"] == "Gave up halfway."


def test_list_books_empty(client: TestClient) -> None:
    response = client.get("/books")
    assert response.status_code == 200
    assert response.json() == []


def test_get_book_by_id(client: TestClient) -> None:
    created = create_book(client)
    response = client.get(f"/books/{created['id']}")
    assert response.status_code == 200
    assert response.json() == created


def test_update_book_is_partial_and_refreshes_updated_at(client: TestClient) -> None:
    created = create_book(client, is_read=False, rating=None, review=None)
    response = client.put(f"/books/{created['id']}", json={"is_read": True, "rating": 4})
    assert response.status_code == 200
    updated = response.json()
    # Sent fields change...
    assert updated["is_read"] is True
    assert updated["rating"] == 4
    # ...untouched fields keep their values.
    assert updated["title"] == created["title"]
    assert updated["author"] == created["author"]
    assert updated["genre"] == created["genre"]
    assert updated["created_at"] == created["created_at"]
    assert updated["updated_at"] > created["updated_at"]
    # And the change is stored, not just echoed back.
    assert client.get(f"/books/{created['id']}").json() == updated


def test_update_can_clear_rating_and_review(client: TestClient) -> None:
    created = create_book(client)
    response = client.put(f"/books/{created['id']}", json={"rating": None, "review": None})
    assert response.status_code == 200
    assert response.json()["rating"] is None
    assert response.json()["review"] is None


def test_delete_book(client: TestClient) -> None:
    created = create_book(client)
    response = client.delete(f"/books/{created['id']}")
    assert response.status_code == 204
    assert response.content == b""
    assert client.get(f"/books/{created['id']}").status_code == 404
    assert client.get("/books").json() == []


def test_full_crud_lifecycle(client: TestClient) -> None:
    book_id = create_book(client, title="The Hobbit", genre="Fantasy")["id"]
    assert titles(client.get("/books")) == ["The Hobbit"]
    response = client.put(f"/books/{book_id}", json={"title": "The Hobbit (2nd ed.)"})
    assert response.status_code == 200
    assert client.get(f"/books/{book_id}").json()["title"] == "The Hobbit (2nd ed.)"
    assert client.delete(f"/books/{book_id}").status_code == 204
    assert client.get("/books").json() == []


# ------------------------------------------------------------------------ Filters


@pytest.fixture
def library(client: TestClient) -> TestClient:
    """A small, varied library to filter against."""
    create_book(client, title="Dune", genre="Sci-Fi", rating=5, is_read=True)
    create_book(client, title="Foundation", genre="Sci-Fi", rating=3, is_read=True)
    create_book(client, title="Neuromancer", genre="Sci-Fi", rating=None, is_read=False)
    create_book(client, title="The Hobbit", genre="Fantasy", rating=4, is_read=True)
    create_book(client, title="Mistborn", genre="Fantasy", rating=5, is_read=False)
    create_book(client, title="Gone Girl", genre="Thriller", rating=None, is_read=False)
    return client


def test_filter_by_genre(library: TestClient) -> None:
    assert titles(library.get("/books", params={"genre": "Fantasy"})) == ["The Hobbit", "Mistborn"]
    assert library.get("/books", params={"genre": "Romance"}).json() == []


def test_filter_by_is_read(library: TestClient) -> None:
    assert titles(library.get("/books", params={"is_read": True})) == [
        "Dune",
        "Foundation",
        "The Hobbit",
    ]
    assert titles(library.get("/books", params={"is_read": False})) == [
        "Neuromancer",
        "Mistborn",
        "Gone Girl",
    ]


def test_filter_by_min_rating_excludes_unrated(library: TestClient) -> None:
    assert titles(library.get("/books", params={"min_rating": 4})) == [
        "Dune",
        "The Hobbit",
        "Mistborn",
    ]
    # min_rating=1 matches every *rated* book but still excludes unrated ones.
    rated = titles(library.get("/books", params={"min_rating": 1}))
    assert "Neuromancer" not in rated
    assert "Gone Girl" not in rated
    assert len(rated) == 4


def test_search_title_and_author(client: TestClient) -> None:
    create_book(client, title="The Hobbit", author="J.R.R. Tolkien", genre="Fantasy")
    create_book(client, title="Emma", author="Jane Austen", genre="Romance")
    create_book(client, title="100% Wolf_", author="Jayne Lyons", genre="Fantasy")

    def found(q: str, **extra: Any) -> list[str]:
        return titles(client.get("/books", params={"q": q, **extra}))

    assert found("hobb") == ["The Hobbit"]
    assert found("AUSTEN") == ["Emma"]
    assert found("tolkien hobbit") == ["The Hobbit"]  # every word, in either field
    assert found("tolkien emma") == []
    assert found("%") == found("_") == ["100% Wolf_"]  # not wildcards
    assert found("ja", genre="Romance") == ["Emma"]
    assert len(found("  ")) == 3
    assert client.get("/books", params={"q": "x" * 101}).status_code == 422


@pytest.mark.parametrize(
    ("sort", "expected"),
    [
        ("oldest", ["dune", "Emma", "Beloved", "Carrie"]),
        ("newest", ["Carrie", "Beloved", "Emma", "dune"]),
        ("title", ["Beloved", "Carrie", "dune", "Emma"]),
        ("rating", ["Carrie", "Emma", "dune", "Beloved"]),  # unrated last, ties A-Z
    ],
)
def test_sort(client: TestClient, sort: str, expected: list[str]) -> None:
    for title, rating in [("dune", 3), ("Emma", 4), ("Beloved", None), ("Carrie", 4)]:
        create_book(client, title=title, rating=rating)
    assert titles(client.get("/books", params={"sort": sort})) == expected


def test_unknown_sort_rejected(client: TestClient) -> None:
    assert client.get("/books", params={"sort": "price"}).status_code == 422


def test_find_duplicates(make_client: Callable[..., TestClient]) -> None:
    gal, mira = make_client("gal"), make_client("mira")
    create_book(gal, title="The  Hobbit", author="J.R.R. Tolkien")
    create_book(gal, title="The Hobbit", author="Someone Else")

    def duplicates(client: TestClient, title: str, author: str) -> list[str]:
        params = {"title": title, "author": author}
        return [b["author"] for b in client.get("/books/duplicates", params=params).json()]

    assert duplicates(gal, " the hobbit ", "j.r.r.  TOLKIEN") == ["J.R.R. Tolkien"]
    assert duplicates(gal, "The Hobbit 2", "J.R.R. Tolkien") == []
    assert duplicates(mira, "The Hobbit", "J.R.R. Tolkien") == []  # other people's books
    assert gal.get("/books/duplicates", params={"title": "x"}).status_code == 422
    # It's only a question: adding the same book again is still allowed.
    create_book(gal, title="The Hobbit", author="J.R.R. Tolkien")
    assert len(duplicates(gal, "The Hobbit", "J.R.R. Tolkien")) == 2


def test_filters_combined(library: TestClient) -> None:
    response = library.get("/books", params={"genre": "Sci-Fi", "is_read": True, "min_rating": 4})
    assert titles(response) == ["Dune"]
    response = library.get("/books", params={"genre": "Fantasy", "min_rating": 5})
    assert titles(response) == ["Mistborn"]
    response = library.get("/books", params={"genre": "Fantasy", "is_read": False})
    assert titles(response) == ["Mistborn"]
    response = library.get("/books", params={"genre": "Thriller", "min_rating": 1})
    assert response.json() == []


# --------------------------------------------------------------------- Validation


@pytest.mark.parametrize("rating", [1, 5])
def test_rating_boundaries_accepted(client: TestClient, rating: int) -> None:
    assert create_book(client, rating=rating)["rating"] == rating


@pytest.mark.parametrize("rating", [0, 6])
def test_rating_out_of_range_rejected(client: TestClient, rating: int) -> None:
    response = client.post("/books", json={**VALID_BOOK, "rating": rating})
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "rating"]


@pytest.mark.parametrize("field", ["title", "author"])
@pytest.mark.parametrize("value", ["", "   "], ids=["empty", "whitespace"])
def test_empty_or_whitespace_title_author_rejected(
    client: TestClient, field: str, value: str
) -> None:
    response = client.post("/books", json={**VALID_BOOK, field: value})
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", field]


def test_invalid_genre_rejected(client: TestClient) -> None:
    response = client.post("/books", json={**VALID_BOOK, "genre": "Horror"})
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "genre"]


@pytest.mark.parametrize("field", ["title", "author", "genre"])
def test_missing_required_field_rejected(client: TestClient, field: str) -> None:
    payload = {k: v for k, v in VALID_BOOK.items() if k != field}
    response = client.post("/books", json=payload)
    assert response.status_code == 422
    assert response.json()["detail"][0]["type"] == "missing"


def test_empty_body_rejected(client: TestClient) -> None:
    assert client.post("/books", json={}).status_code == 422


@pytest.mark.parametrize("rating", [0, 6])
def test_invalid_rating_via_put_rejected(client: TestClient, rating: int) -> None:
    created = create_book(client, rating=3)
    response = client.put(f"/books/{created['id']}", json={"rating": rating})
    assert response.status_code == 422
    # The stored book is unchanged.
    assert client.get(f"/books/{created['id']}").json()["rating"] == 3


@pytest.mark.parametrize(
    "payload",
    [{"title": "  "}, {"author": ""}, {"genre": "Horror"}, {"title": None}, {"is_read": None}],
    ids=["blank-title", "empty-author", "bad-genre", "null-title", "null-is_read"],
)
def test_invalid_fields_via_put_rejected(client: TestClient, payload: dict[str, Any]) -> None:
    created = create_book(client)
    response = client.put(f"/books/{created['id']}", json=payload)
    assert response.status_code == 422


@pytest.mark.parametrize("min_rating", [0, 6])
def test_min_rating_filter_out_of_range_rejected(client: TestClient, min_rating: int) -> None:
    response = client.get("/books", params={"min_rating": min_rating})
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["query", "min_rating"]


def test_invalid_genre_filter_rejected(client: TestClient) -> None:
    assert client.get("/books", params={"genre": "Horror"}).status_code == 422


# ---------------------------------------------------------------------------- 404


def test_get_missing_book_returns_404(client: TestClient) -> None:
    response = client.get(f"/books/{MISSING_ID}")
    assert response.status_code == 404
    assert response.json() == {"detail": "Book not found"}


def test_update_missing_book_returns_404(client: TestClient) -> None:
    response = client.put(f"/books/{MISSING_ID}", json={"rating": 3})
    assert response.status_code == 404
    assert response.json() == {"detail": "Book not found"}


def test_delete_missing_book_returns_404(client: TestClient) -> None:
    response = client.delete(f"/books/{MISSING_ID}")
    assert response.status_code == 404
    assert response.json() == {"detail": "Book not found"}


def test_404_documented_in_openapi(client: TestClient) -> None:
    spec = client.get("/openapi.json").json()
    operations = spec["paths"]["/books/{book_id}"]
    for method in ("get", "put", "delete"):
        not_found = operations[method]["responses"].get("404")
        assert not_found is not None, f"404 not documented on {method.upper()}"
        assert not_found["description"] == "Book not found"
        schema_ref = not_found["content"]["application/json"]["schema"]["$ref"]
        assert schema_ref == "#/components/schemas/ErrorResponse"
    error_schema = spec["components"]["schemas"]["ErrorResponse"]
    assert error_schema["properties"]["detail"]["type"] == "string"


# ------------------------------------------------------------------------- Tropes


def test_new_book_has_no_tropes_by_default(client: TestClient) -> None:
    assert create_book(client)["tropes"] == []


def test_create_with_tropes_normalises_and_dedupes(client: TestClient) -> None:
    book = create_book(
        client,
        tropes=["  Enemies   to Lovers ", "found family", "enemies to lovers", "FOUND FAMILY"],
    )
    assert book["tropes"] == ["enemies to lovers", "found family"]
    assert client.get(f"/books/{book['id']}").json()["tropes"] == [
        "enemies to lovers",
        "found family",
    ]


def test_tropes_are_shared_between_books(client: TestClient) -> None:
    create_book(client, title="A", tropes=["Slow Burn"])
    create_book(client, title="B", tropes=["slow burn", "chosen one"])
    assert client.get("/tropes").json() == [
        {"name": "chosen one", "book_count": 1},
        {"name": "slow burn", "book_count": 2},
    ]


def test_update_replaces_tropes(client: TestClient) -> None:
    book = create_book(client, tropes=["slow burn", "chosen one"])
    response = client.put(f"/books/{book['id']}", json={"tropes": ["Found Family"]})
    assert response.status_code == 200
    assert response.json()["tropes"] == ["found family"]


def test_update_with_empty_list_clears_tropes(client: TestClient) -> None:
    book = create_book(client, tropes=["slow burn"])
    response = client.put(f"/books/{book['id']}", json={"tropes": []})
    assert response.json()["tropes"] == []


def test_update_without_tropes_keeps_them(client: TestClient) -> None:
    book = create_book(client, tropes=["slow burn"])
    response = client.put(f"/books/{book['id']}", json={"rating": 2})
    assert response.json()["tropes"] == ["slow burn"]


def test_update_null_tropes_rejected(client: TestClient) -> None:
    book = create_book(client, tropes=["slow burn"])
    response = client.put(f"/books/{book['id']}", json={"tropes": None})
    assert response.status_code == 422
    assert "tropes cannot be null" in response.text


@pytest.mark.parametrize(
    ("tropes", "error_type"),
    [
        (["   "], "string_too_short"),
        (["x" * 51], "string_too_long"),
        ([f"trope {i}" for i in range(21)], "too_long"),
        ("slow burn", "list_type"),
        ([3], "string_type"),
    ],
    ids=["blank", "too-long-name", "too-many", "not-a-list", "not-a-string"],
)
def test_invalid_tropes_rejected(client: TestClient, tropes: Any, error_type: str) -> None:
    response = client.post("/books", json={**VALID_BOOK, "tropes": tropes})
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail[0]["type"] == error_type
    assert detail[0]["loc"][:2] == ["body", "tropes"]


def test_filter_by_trope_is_case_and_space_insensitive(client: TestClient) -> None:
    create_book(client, title="Pride", tropes=["enemies to lovers"])
    create_book(client, title="Emma", tropes=["matchmaking"])
    create_book(client, title="Plain")
    assert titles(client.get("/books", params={"trope": "Enemies  To Lovers"})) == ["Pride"]
    assert titles(client.get("/books", params={"trope": "nobody uses this"})) == []


def test_trope_filter_combines_with_other_filters(client: TestClient) -> None:
    create_book(client, title="A", genre="Romance", is_read=True, tropes=["slow burn"])
    create_book(client, title="B", genre="Fantasy", is_read=True, tropes=["slow burn"])
    create_book(client, title="C", genre="Romance", is_read=False, tropes=["slow burn"])
    response = client.get(
        "/books", params={"trope": "slow burn", "genre": "Romance", "is_read": True}
    )
    assert titles(response) == ["A"]


@pytest.mark.parametrize("trope", ["", "x" * 51])
def test_invalid_trope_filter_rejected(client: TestClient, trope: str) -> None:
    assert client.get("/books", params={"trope": trope}).status_code == 422


def test_tropes_list_ignores_unused_tropes(client: TestClient) -> None:
    book = create_book(client, tropes=["slow burn"])
    create_book(client, title="Other", tropes=["heist"])
    client.put(f"/books/{book['id']}", json={"tropes": []})
    assert client.get("/tropes").json() == [{"name": "heist", "book_count": 1}]


def test_deleting_a_book_releases_its_tropes(client: TestClient) -> None:
    book = create_book(client, tropes=["slow burn"])
    assert client.delete(f"/books/{book['id']}").status_code == 204
    assert client.get("/tropes").json() == []
    # The trope can be used again afterwards.
    assert create_book(client, tropes=["slow burn"])["tropes"] == ["slow burn"]


def test_tropes_empty_when_no_books(client: TestClient) -> None:
    assert client.get("/tropes").json() == []


# ------------------------------------------------------------------------- Health


def test_health_ok(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_returns_503_when_database_fails(client: TestClient) -> None:
    class BrokenSession:
        def execute(self, *_: Any) -> None:
            raise OperationalError("SELECT 1", {}, Exception("disk I/O error"))

    app.dependency_overrides[get_db] = lambda: BrokenSession()
    response = client.get("/health")
    assert response.status_code == 503
    assert response.json() == {"detail": "Database unavailable"}


# --------------------------------------------------------------------------- CORS

DEV_ORIGIN = "http://localhost:5173"


def preflight(client: TestClient, origin: str, method: str = "POST") -> Any:
    return client.options(
        "/books",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": method,
            "Access-Control-Request-Headers": "content-type",
        },
    )


def test_cors_default_origin_is_vite_dev_server() -> None:
    assert parse_cors_origins(None) == [DEV_ORIGIN]
    assert DEFAULT_CORS_ORIGINS == DEV_ORIGIN


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("http://a.test", ["http://a.test"]),
        (" http://a.test/ , http://b.test:8080 ,", ["http://a.test", "http://b.test:8080"]),
        ("", []),
    ],
    ids=["single", "list-with-spaces-and-trailing-slash", "empty-disables"],
)
def test_parse_cors_origins(value: str, expected: list[str]) -> None:
    assert parse_cors_origins(value) == expected


@pytest.mark.parametrize("method", ["GET", "POST", "PUT", "DELETE"])
def test_cors_preflight_allowed_for_default_origin(client: TestClient, method: str) -> None:
    response = preflight(client, DEV_ORIGIN, method)
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == DEV_ORIGIN
    assert method in response.headers["access-control-allow-methods"]
    assert "content-type" in response.headers["access-control-allow-headers"].lower()


def test_cors_simple_request_gets_allow_origin_header(client: TestClient) -> None:
    response = client.get("/books", headers={"Origin": DEV_ORIGIN})
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == DEV_ORIGIN


def test_cors_unknown_origin_rejected(client: TestClient) -> None:
    response = preflight(client, "http://evil.test")
    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers
    simple = client.get("/books", headers={"Origin": "http://evil.test"})
    assert "access-control-allow-origin" not in simple.headers


@pytest.fixture
def reload_main(monkeypatch: pytest.MonkeyPatch) -> Generator[Any, None, None]:
    """Re-import app.main under a patched environment, then restore the original."""

    def _reload(**env: str) -> Any:
        for key, value in env.items():
            monkeypatch.setenv(key, value)
        return importlib.reload(main_module)

    yield _reload
    monkeypatch.undo()
    importlib.reload(main_module)


def test_cors_origins_read_from_env_var(reload_main: Any) -> None:
    module = reload_main(CORS_ORIGINS="http://app.test, http://localhost:8080")
    with TestClient(module.app) as env_client:
        for origin in ("http://app.test", "http://localhost:8080"):
            response = preflight(env_client, origin)
            assert response.status_code == 200
            assert response.headers["access-control-allow-origin"] == origin
        # Setting the variable replaces the default instead of adding to it.
        assert preflight(env_client, DEV_ORIGIN).status_code == 400


# ----------------------------------------------------------------------- Database


def test_get_db_yields_session_and_closes_it() -> None:
    """The real get_db dependency (not the test override) opens and closes a session."""
    dependency = get_db()
    db = next(dependency)
    assert isinstance(db, Session)
    assert db.execute(text("SELECT 1")).scalar_one() == 1
    assert db.in_transaction()
    # Finishing the generator (what FastAPI does after the response) runs `finally`.
    with pytest.raises(StopIteration):
        next(dependency)
    assert not db.in_transaction()


def test_get_db_closes_session_on_error() -> None:
    """If the request handler raises, the session is still closed."""
    dependency = get_db()
    db = next(dependency)
    db.execute(text("SELECT 1"))
    with pytest.raises(RuntimeError):
        dependency.throw(RuntimeError("handler failed"))
    assert not db.in_transaction()


def test_default_database_dir_is_created(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Run from an empty temp dir so the relative ./data path never hits the real one.
    monkeypatch.chdir(tmp_path)
    assert not (tmp_path / "data").exists()
    ensure_sqlite_dir(DEFAULT_DATABASE_URL)
    assert (tmp_path / "data").is_dir()
    ensure_sqlite_dir(DEFAULT_DATABASE_URL)  # idempotent: no error if it already exists


def test_custom_database_url_dir_is_created(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_file = tmp_path / "nested" / "dir" / "books.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file}")
    ensure_sqlite_dir(os.environ["DATABASE_URL"])
    assert db_file.parent.is_dir()
    assert not db_file.exists()  # only the directory; SQLite creates the file itself


@pytest.mark.parametrize("url", ["sqlite://", "sqlite:///:memory:"])
def test_in_memory_database_creates_no_dirs(
    url: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    ensure_sqlite_dir(url)
    assert list(tmp_path.iterdir()) == []


# -------------------------------------------------------------------- Persistence


def test_data_persists_across_engine_rebuild(tmp_path: Path) -> None:
    """Simulate an app restart: write with one engine, read back with a fresh one."""
    db_url = f"sqlite:///{tmp_path / 'books.db'}"

    def build_session_factory() -> tuple[Any, sessionmaker[Session]]:
        engine = create_engine(db_url, connect_args={"check_same_thread": False})
        Base.metadata.create_all(bind=engine)  # no-op on the second run
        return engine, sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_with(factory: sessionmaker[Session]) -> None:
        def override_get_db() -> Generator[Session, None, None]:
            db = factory()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_get_db

    try:
        # "First run": create a book, then fully dispose of the engine.
        engine, factory = build_session_factory()
        override_with(factory)
        with TestClient(app) as client:
            client.post(
                "/auth/register",
                json={"username": "keeper", "email": "keeper@example.com", "password": "x" * 12},
            )
            created = create_book(client, title="Persistent Book")
            session_cookie = client.cookies.get("bv_session")
        engine.dispose()

        # "Second run": a brand-new engine on the same file must see the book.
        engine, factory = build_session_factory()
        override_with(factory)
        with TestClient(app) as client:
            # The login survives the restart too: the session lives in the database.
            client.cookies.set("bv_session", session_cookie)
            response = client.get(f"/books/{created['id']}")
            assert response.status_code == 200
            assert response.json() == created
            assert titles(client.get("/books")) == ["Persistent Book"]
        engine.dispose()
    finally:
        app.dependency_overrides.clear()
