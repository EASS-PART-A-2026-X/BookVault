"""Book covers, with fake Wikipedia and Open Library sites: nothing leaves the machine."""

from collections.abc import Callable
from datetime import timedelta
from pathlib import Path
from typing import Any

import httpx2 as httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, select, text, update
from sqlalchemy.orm import Session, sessionmaker

from app import models
from app.cover_key import cover_key
from app.covers import _now, find_cover, image_type, language_of, look_up_next, make_client
from app.database import Base
from app.migrations import migrate
from app.models import Cover, OwnCover
from tests.conftest import DEFAULT_PASSWORD

MakeClient = Callable[[str], TestClient]
JPEG = b"\xff\xd8\xff" + b"cover"
CONTACT = "https://vault.example.com"


class FakeSites:
    """Answers like the real sites. `articles`: per Wikipedia language."""

    def __init__(self) -> None:
        self.articles: dict[str, list[dict[str, Any]]] = {}
        self.works: list[dict[str, Any]] = []
        self.file_text = ""
        self.image = JPEG
        self.down: set[str] = set()
        self.requests: list[httpx.Request] = []

    def article(
        self, lang: str, title: str, about: str, picture: str = "", intro: str = ""
    ) -> None:
        source = picture or f"https://upload.wikimedia.org/wikipedia/{lang}/1/12/Cover.jpg"
        found = self.articles.setdefault(lang, [])
        found.append(
            {
                "title": title,
                "description": about,
                "extract": "",
                "index": len(found),
                "thumbnail": {"source": source},
            }
        )

    def edition(self, title: str, author: str, language: list[str], cover: int = 7) -> None:
        edition = {"title": title, "language": language, "cover_i": cover}
        self.works.append({"author_name": [author], "editions": {"docs": [edition]}})

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        host = request.url.host
        if host in self.down:
            return httpx.Response(503)
        if host.endswith(".wikipedia.org"):
            if "titles" in request.url.params:
                return httpx.Response(200, json={"query": {"pages": [{"text": self.file_text}]}})
            pages = self.articles.get(host.split(".")[0], [])
            return httpx.Response(200, json={"query": {"pages": dict(enumerate(pages))}})
        if host == "openlibrary.org":
            return httpx.Response(200, json={"docs": self.works})
        return httpx.Response(200, content=self.image)

    def asked(self, host: str) -> list[httpx.Request]:
        return [r for r in self.requests if host in r.url.host]


@pytest.fixture
def sites() -> FakeSites:
    return FakeSites()


def client_for(sites: Callable[..., httpx.Response], contact: str = CONTACT) -> httpx.Client:
    return make_client(httpx.MockTransport(sites), contact)


def find(sites: FakeSites, title: str, author: str) -> str | None:
    """The address of the picture that was chosen."""
    with client_for(sites) as client:
        if find_cover(client, title, author) is None:
            return None
    return str(sites.requests[-1].url)


# --------------------------------------------------------------------- Language and names


@pytest.mark.parametrize(
    ("title", "author", "language"),
    [
        ("חולית", "Frank Herbert", "he"),
        ("Dune", "פרנק הרברט", "en"),
        ("Мастер и Маргарита", "", "ru"),
        ("ألف ليلة وليلة", "", "ar"),
        ("1984", "ג'ורג' אורוול", "he"),  # no letters: the author decides
        ("1984", "George Orwell", "en"),
        ("???", "!!!", "en"),
    ],
)
def test_language_comes_from_the_letters(title: str, author: str, language: str) -> None:
    assert language_of(title, author) == language


def test_the_same_book_typed_differently_shares_a_cover() -> None:
    assert cover_key("The  HOBBIT!", "J.R.R. Tolkien") == cover_key("the hobbit", "j r r tolkien")
    assert cover_key("Dune", "Frank Herbert") != cover_key("חולית", "Frank Herbert")


# ------------------------------------------------------------------------------- Finding


def test_a_hebrew_title_gets_the_hebrew_edition(sites: FakeSites) -> None:
    he = "https://upload.wikimedia.org/wikipedia/he/e/e2/DuneHebrewCover.png"
    sites.article("he", "חולית", "דף פירושונים")
    sites.article("he", "חולית (סרט)", "סרט מדע בדיוני על פי הספר של פרנק הרברט")
    sites.article("he", "חולית (ספר)", "ספר מאת פרנק הרברט", he)
    sites.edition("Dune", "Frank Herbert", ["eng"])
    assert find(sites, "חולית", "פרנק הרברט") == he
    assert not sites.asked("en.wikipedia.org")
    assert {r.headers["user-agent"] for r in sites.requests} == {f"BookCoverLookup/1.0 ({CONTACT})"}


def test_spelling_variants_and_a_foreign_author_name_still_match(sites: FakeSites) -> None:
    sites.article("he", "אשה בורחת מבשורה", "ספר מאת דויד גרוסמן")
    assert find(sites, "אישה בורחת מבשורה", "דוד גרוסמן")
    assert find(sites, "אישה בורחת מבשורה", "David Grossman")


def test_an_extra_or_missing_the_still_matches(sites: FakeSites) -> None:
    sites.article("en", "Fourth Wing", "2023 novel by Rebecca Yarros")
    sites.article("en", "The Hobbit", "1937 novel by J. R. R. Tolkien")
    assert find(sites, "the fourth wing", "rebecca yarros")
    assert find(sites, "hobbit", "tolkien")
    assert find(sites, "the wing", "rebecca yarros") is None


@pytest.mark.parametrize(
    ("title", "about", "picture"),
    [
        ("הבית", "ספר מאת סופרת אחרת", ""),  # another book with this title
        ("הבית הגדול", "ספר מאת דנה כהן", ""),  # another title
        ("הבית", "סרט ישראלי מאת דנה כהן", ""),  # not a book
        # A shared picture: usually the original edition.
        ("הבית", "ספר מאת דנה כהן", "https://upload.wikimedia.org/wikipedia/commons/1/12/A.jpg"),
    ],
)
def test_no_cover_rather_than_a_wrong_one(
    sites: FakeSites, title: str, about: str, picture: str
) -> None:
    sites.article("he", title, about, picture)
    assert find(sites, "הבית", "דנה כהן") is None


def test_a_picture_of_a_foreign_edition_is_skipped(sites: FakeSites) -> None:
    sites.article("he", "הנסיך הקטן", "ספר מאת אנטואן דה סנט-אכזופרי")
    sites.file_text = "כריכת הספר הנסיך הקטן בצרפתית"
    assert find(sites, "הנסיך הקטן", "אנטואן דה סנט-אכזופרי") is None
    sites.file_text = "כריכת הספר, תרגום מצרפתית"
    assert find(sites, "הנסיך הקטן", "אנטואן דה סנט-אכזופרי")


def test_open_library_needs_the_same_title_in_a_fitting_language(sites: FakeSites) -> None:
    title, author = "El amor en los tiempos del cólera", "Gabriel García Márquez"
    sites.edition("Love in the Time of Cholera", author, ["eng"], 1)
    sites.edition(title, "Somebody Else", ["spa"], 2)
    sites.edition(title, author, ["chi"], 3)  # a translation filed under the original title
    sites.edition(title, author, [], 4)
    assert find(sites, title, author) is None
    sites.edition("El amor en los tiempos del colera", "Gabriel Garcia Marquez", ["spa"], 5)
    assert "/b/id/5-M.jpg" in (find(sites, title, author) or "")


def test_wikipedia_is_not_asked_without_a_contact(sites: FakeSites) -> None:
    sites.article("en", "Dune", "novel by Frank Herbert")
    with client_for(sites, contact="") as client:
        assert find_cover(client, "Dune", "Frank Herbert") is None
    assert not sites.asked("wikipedia.org")


def test_one_site_down_is_only_a_problem_if_the_other_has_nothing(sites: FakeSites) -> None:
    sites.down = {"en.wikipedia.org"}
    with client_for(sites) as client, pytest.raises(httpx.HTTPError):
        find_cover(client, "Dune", "Frank Herbert")
    sites.edition("Dune", "Frank Herbert", ["eng"])
    assert find(sites, "Dune", "Frank Herbert")


@pytest.mark.parametrize(
    "url",
    [
        "http://169.254.169.254/",
        "https://evil.example/wikipedia/en/a.jpg",
        "https://a.xwikipedia.org/",
    ],
)
def test_never_connects_anywhere_else(sites: FakeSites, url: str) -> None:
    def redirect(request: httpx.Request) -> httpx.Response:
        sites.requests.append(request)
        return httpx.Response(302, headers={"Location": url})

    with client_for(redirect) as client, pytest.raises(httpx.RequestError):
        client.get("https://covers.openlibrary.org/b/id/1-M.jpg")
    assert len(sites.requests) == 1


def test_only_real_and_reasonably_small_pictures_are_kept(sites: FakeSites) -> None:
    sites.edition("Dune", "Frank Herbert", ["eng"])
    for bad in (b"<svg onload=alert(1)>", b"<html>", b"", JPEG + b"x" * 1_000_000):
        sites.image = bad
        assert find(sites, "Dune", "Frank Herbert") is None
    assert image_type(b"\x89PNG\r\n\x1a\n") == "image/png"
    assert image_type(b"GIF89a") == "image/gif"
    assert image_type(b"RIFF1234WEBP") == "image/webp"


# ------------------------------------------------------------------- Storing and serving


@pytest.fixture
def look_up(
    engine: Engine, sites: FakeSites, monkeypatch: pytest.MonkeyPatch
) -> Callable[[], bool]:
    """What the background thread does for one book, but now."""
    monkeypatch.setattr(models, "COVER_LOOKUP", True)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def run() -> bool:
        with client_for(sites) as client:
            return look_up_next(factory, client)

    return run


DUNE = {"title": "Dune", "author": "Frank Herbert", "genre": "Sci-Fi"}


def test_a_new_book_gets_its_cover_and_only_readers_can_load_it(
    make_client: MakeClient,
    anon_client: TestClient,
    sites: FakeSites,
    look_up: Callable[[], bool],
) -> None:
    sites.edition("Dune", "Frank Herbert", ["eng"])
    gal, other = make_client("gal"), make_client("other")
    book = gal.post("/books", json=DUNE).json()
    assert (book["cover_url"], book["cover_pending"]) == (None, True)
    other.post("/books", json=DUNE | {"title": "DUNE"})

    assert look_up() is True
    assert look_up() is False  # one lookup for both of them
    book = gal.get(f"/books/{book['id']}").json()
    assert book["cover_pending"] is False
    response = gal.get(book["cover_url"])
    assert (response.status_code, response.content) == (200, JPEG)
    assert response.headers["content-type"] == "image/jpeg"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert "private" in response.headers["cache-control"]
    assert other.get("/books").json()[0]["cover_url"] == book["cover_url"]

    assert anon_client.get(book["cover_url"]).status_code == 401
    assert gal.get("/covers/made-up").status_code == 404


def test_renaming_a_book_looks_for_the_other_edition(
    client: TestClient, sites: FakeSites, look_up: Callable[[], bool], engine: Engine
) -> None:
    sites.edition("Dune", "Frank Herbert", ["eng"])
    sites.article("he", "חולית", "ספר מאת פרנק הרברט")
    book = client.post("/books", json=DUNE).json()
    look_up()
    english = client.get(f"/books/{book['id']}").json()["cover_url"]

    changed = client.put(f"/books/{book['id']}", json={"title": "חולית"}).json()
    assert (changed["cover_url"], changed["cover_pending"]) == (None, True)
    look_up()
    assert client.get(f"/books/{book['id']}").json()["cover_url"] not in (None, english)
    with Session(engine) as db:  # nobody has the English one any more
        assert db.scalars(select(Cover.key)).all() == [cover_key("חולית", "Frank Herbert")]


def test_not_found_is_remembered_and_asked_again_later(
    client: TestClient, sites: FakeSites, look_up: Callable[[], bool], engine: Engine
) -> None:
    book = client.post("/books", json=DUNE).json()
    sites.down = {"openlibrary.org"}
    look_up()
    found = client.get(f"/books/{book['id']}").json()
    assert (found["cover_url"], found["cover_pending"]) == (None, False)
    assert look_up() is False
    with Session(engine) as db:
        soon = db.scalar(select(Cover.retry_at))
        assert soon and soon < _now() + timedelta(hours=1)  # a site was down: try again soon
        db.execute(update(Cover).values(retry_at=_now() - timedelta(seconds=1)))
        db.commit()

    sites.down = set()
    look_up()
    with Session(engine) as db:
        later = db.scalar(select(Cover.retry_at))
        assert later and later > _now() + timedelta(days=7)  # there is none: no hurry


def test_switched_off_means_not_pending(client: TestClient) -> None:
    book = client.post("/books", json=DUNE).json()
    assert (book["cover_url"], book["cover_pending"]) == (None, False)


def test_migrate_gives_old_books_a_cover_key(tmp_path: Path) -> None:
    engine = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    Base.metadata.create_all(bind=engine)
    with engine.begin() as conn:
        conn.execute(text("DROP INDEX ix_books_cover_key"))
        conn.execute(text("ALTER TABLE books DROP COLUMN cover_key"))
        conn.execute(
            text(
                "INSERT INTO books (id, title, author, genre, is_read, created_at, updated_at) "
                "VALUES (1, 'Dune', 'Frank Herbert', 'Sci-Fi', 0, '2026-10-01', '2026-10-01')"
            )
        )
    assert migrate(engine) == ["books.cover_key"]
    with engine.connect() as conn:
        row = conn.execute(text("SELECT cover_key, updated_at FROM books")).one()
    assert tuple(row) == (cover_key("Dune", "Frank Herbert"), "2026-10-01")
    assert migrate(engine) == []
    engine.dispose()


# ----------------------------------------------------------------------- Your own picture

PNG = b"\x89PNG\r\n\x1a\n" + b"mine"


def test_your_own_picture_replaces_the_found_one_until_removed(
    client: TestClient, sites: FakeSites, look_up: Callable[[], bool]
) -> None:
    sites.edition("Dune", "Frank Herbert", ["eng"])
    url = f"/books/{client.post('/books', json=DUNE).json()['id']}"
    look_up()
    found = client.get(url).json()

    mine = client.put(f"{url}/cover", content=PNG).json()
    assert mine["cover_is_own"] is True
    assert mine["updated_at"] == found["updated_at"]
    picture = client.get(mine["cover_url"])
    assert (picture.content, picture.headers["content-type"]) == (PNG, "image/png")
    again = client.put(f"{url}/cover", content=JPEG).json()
    assert again["cover_url"] != mine["cover_url"]  # browsers keep the old address cached
    assert client.get(mine["cover_url"]).status_code == 404

    removed = client.delete(f"{url}/cover").json()
    assert (removed["cover_url"], removed["cover_is_own"]) == (found["cover_url"], False)
    assert client.get(again["cover_url"]).status_code == 404
    assert client.delete(f"{url}/cover").status_code == 200  # nothing left to remove


def test_only_people_who_may_see_the_book_see_the_picture(
    make_client: MakeClient, anon_client: TestClient
) -> None:
    gal, other = make_client("gal"), make_client("other")
    url = f"/books/{gal.post('/books', json=DUNE).json()['id']}/cover"
    assert other.put(url, content=PNG).status_code == 404
    assert anon_client.put(url, content=PNG).status_code == 401
    cover = gal.put(url, content=PNG).json()["cover_url"]
    assert other.delete(url).status_code == 404
    assert other.get(cover).status_code == 404  # gal is private

    gal.patch("/users/me", json={"is_public": True})
    assert other.get(cover).content == PNG
    assert other.get("/users/gal/books").json()[0]["cover_url"] == cover


def test_uploads_must_be_small_pictures(client: TestClient) -> None:
    url = f"/books/{client.post('/books', json=DUNE).json()['id']}/cover"
    assert client.put(url, content=b"<svg onload=alert(1)>").status_code == 415
    assert client.put(url, content=b"").status_code == 415
    assert client.put(url, content=PNG + b"x" * 1_000_000).status_code == 413
    assert client.get("/books").json()[0]["cover_is_own"] is False


def test_deleting_the_book_or_the_account_deletes_the_picture(
    make_client: MakeClient, engine: Engine
) -> None:
    def pictures() -> int:
        with Session(engine) as db:
            return len(db.scalars(select(OwnCover.book_id)).all())

    gal = make_client("gal")
    ids = [gal.post("/books", json=DUNE).json()["id"] for _ in range(2)]
    for book_id in ids:
        assert gal.put(f"/books/{book_id}/cover", content=PNG).status_code == 200
    assert gal.delete(f"/books/{ids[0]}").status_code == 204
    assert pictures() == 1
    payload = {"current_password": DEFAULT_PASSWORD}
    assert gal.post("/auth/delete-account", json=payload).status_code == 204
    assert pictures() == 0
