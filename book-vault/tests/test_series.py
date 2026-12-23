"""Stand-alone or part of a series: rules, updates, filters and GET /series."""

from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient

BOOK: dict[str, Any] = {"title": "Dune", "author": "Frank Herbert", "genre": "Sci-Fi"}


def add(client: TestClient, title: str = "Dune", **extra: Any) -> dict[str, Any]:
    response = client.post("/books", json={**BOOK, "title": title, **extra})
    assert response.status_code == 201, response.text
    return response.json()


def in_series(client: TestClient, title: str, name: str) -> dict[str, Any]:
    return add(client, title, book_type="series", series_name=name)


def kind(book: dict[str, Any]) -> tuple[str | None, str | None]:
    return book["book_type"], book["series_name"]


def titles(client: TestClient, **params: str) -> list[str]:
    response = client.get("/books", params=params)
    assert response.status_code == 200, response.text
    return [book["title"] for book in response.json()]


def test_create(client: TestClient) -> None:
    assert kind(add(client)) == (None, None)
    assert kind(add(client, book_type="standalone")) == ("standalone", None)
    assert kind(in_series(client, "Dune", "  Dune   Saga ")) == ("series", "Dune Saga")


@pytest.mark.parametrize(
    ("extra", "field"),
    [
        ({"book_type": "series"}, "series_name"),
        ({"book_type": "series", "series_name": None}, "series_name"),
        ({"book_type": "series", "series_name": "   "}, "series_name"),
        ({"book_type": "series", "series_name": "x" * 101}, "series_name"),
        ({"book_type": "standalone", "series_name": "Dune"}, "series_name"),
        ({"series_name": "Dune"}, "series_name"),
        ({"book_type": "trilogy", "series_name": "Dune"}, "book_type"),
    ],
)
def test_invalid(client: TestClient, extra: dict[str, Any], field: str) -> None:
    url = f"/books/{add(client)['id']}"
    for response in (client.post("/books", json={**BOOK, **extra}), client.put(url, json=extra)):
        assert response.status_code == 422
        assert [e["loc"] for e in response.json()["detail"]] == [["body", field]]
    assert kind(client.get(url).json()) == (None, None)


def test_update(client: TestClient) -> None:
    url = f"/books/{in_series(client, 'Dune', 'Dune')['id']}"

    def put(**changes: Any) -> tuple[str | None, str | None]:
        response = client.put(url, json=changes)
        assert response.status_code == 200, response.text
        return kind(response.json())

    assert put(is_read=True) == ("series", "Dune")
    assert put(series_name=None) == ("series", "Dune")  # never a series without a name
    assert put(book_type="series", series_name="Dune Saga") == ("series", "Dune Saga")
    assert put(book_type="standalone") == ("standalone", None)


def test_filters(client: TestClient) -> None:
    add(client, "Not said")
    add(client, "Alone", book_type="standalone")
    in_series(client, "One", "האמפיריאן")
    in_series(client, "Two", "Émile")
    in_series(client, "Three", "émile")
    assert titles(client, book_type="standalone") == ["Alone"]
    assert titles(client, book_type="series") == ["One", "Two", "Three"]
    assert titles(client, series="האמפיריאן") == ["One"]
    assert titles(client, series=" ÉMILE ") == ["Two", "Three"]
    assert titles(client, series="nope") == []
    assert titles(client, series="émile", q="two") == ["Two"]
    assert client.get("/books", params={"book_type": "trilogy"}).status_code == 422


def test_list_series_counts_only_your_own(
    make_client: Callable[..., TestClient], anon_client: TestClient
) -> None:
    gal, other = make_client("gal"), make_client("other")
    for title, name in [("A", "zodiac"), ("B", "dune"), ("C", "Dune"), ("D", "Dune")]:
        in_series(gal, title, name)
    in_series(other, "E", "Secret")
    assert gal.get("/series").json() == [
        {"name": "Dune", "book_count": 3},
        {"name": "zodiac", "book_count": 1},
    ]
    assert titles(gal, series="Secret") == []
    assert anon_client.get("/series").status_code == 401
