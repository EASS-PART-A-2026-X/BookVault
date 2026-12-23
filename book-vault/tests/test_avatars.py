"""Profile pictures: upload, change, remove, and who sees them."""

from collections.abc import Callable

from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from app.models import UserPicture
from tests.conftest import DEFAULT_PASSWORD

MakeClient = Callable[..., TestClient]
URL = "/users/me/picture"
PNG = b"\x89PNG\r\n\x1a\n" + b"me"
JPEG = b"\xff\xd8\xff" + b"me again"


def test_upload_change_and_remove(client: TestClient) -> None:
    assert client.get("/auth/me").json()["avatar_url"] is None
    first = client.put(URL, content=PNG).json()["avatar_url"]
    assert client.get("/auth/me").json()["avatar_url"] == first
    picture = client.get(first)
    assert (picture.content, picture.headers["content-type"]) == (PNG, "image/png")
    assert picture.headers["x-content-type-options"] == "nosniff"

    second = client.put(URL, content=JPEG).json()["avatar_url"]
    assert second != first  # browsers keep the old address cached
    assert client.get(first).status_code == 404
    assert client.get(second).content == JPEG

    assert client.delete(URL).json()["avatar_url"] is None
    assert client.get(second).status_code == 404
    assert client.delete(URL).status_code == 200  # nothing left to remove


def test_everyone_logged_in_sees_it_like_your_name(
    make_client: MakeClient, anon_client: TestClient
) -> None:
    gal, other = make_client("gal"), make_client("other")
    url = gal.put(URL, content=PNG).json()["avatar_url"]
    assert other.get("/users/gal").json()["avatar_url"] == url  # gal is private
    assert other.get("/users", params={"q": "gal"}).json()[0]["avatar_url"] == url
    assert other.get(url).content == PNG
    gal.post("/users/other/follow")
    assert other.get("/follow-requests").json()[0]["avatar_url"] == url
    assert other.get("/auth/me").json()["avatar_url"] is None

    assert anon_client.get(url).status_code == 401
    assert anon_client.put(URL, content=PNG).status_code == 401
    assert anon_client.delete(URL).status_code == 401


def test_uploads_must_be_small_pictures(client: TestClient) -> None:
    assert client.put(URL, content=b"<svg onload=alert(1)>").status_code == 415
    assert client.put(URL, content=b"").status_code == 415
    assert client.put(URL, content=PNG + b"x" * 1_000_000).status_code == 413
    assert client.get("/auth/me").json()["avatar_url"] is None


def test_deleting_the_account_deletes_the_picture(make_client: MakeClient, engine: Engine) -> None:
    gal, other = make_client("gal"), make_client("other")
    url = gal.put(URL, content=PNG).json()["avatar_url"]
    other.put(URL, content=PNG)
    payload = {"current_password": DEFAULT_PASSWORD}
    assert gal.post("/auth/delete-account", json=payload).status_code == 204
    assert other.get(url).status_code == 404
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(UserPicture)) == 1
