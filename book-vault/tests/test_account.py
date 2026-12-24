"""Confirming an email, deleting an account, and the reading statistics."""

import re
from collections.abc import Callable
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, func, select, text, update
from sqlalchemy.orm import Session

from app.auth import (
    ALREADY_CONFIRMED,
    CONFIRM_EMAILS_PER_HOUR,
    CONFIRM_INVALID,
    NO_EMAIL,
    USERNAME_TAKEN,
    WRONG_PASSWORD,
    _now,
)
from app.database import Base
from app.mailer import Email, MemoryMailer
from app.main import app
from app.migrations import migrate
from app.models import EmailConfirmation, User
from tests.conftest import DEFAULT_PASSWORD, email_for

MakeClient = Callable[[str], TestClient]


@pytest.fixture
def gal(anon_client: TestClient) -> TestClient:
    """Signs up directly (make_client throws the confirmation email away)."""
    response = anon_client.post(
        "/auth/register",
        json={"username": "gal", "email": email_for("gal"), "password": DEFAULT_PASSWORD},
    )
    assert response.status_code == 201
    assert response.json()["email_verified"] is False
    return anon_client


def token_from(message: Email) -> str:
    return message.body.split("token=")[1].split()[0]


def confirm(client: TestClient, token: str) -> Any:
    return client.post("/auth/email/confirm", json={"token": token})


def is_verified(client: TestClient) -> bool:
    return client.get("/auth/me").json()["email_verified"]


# ----------------------------------------------------------------------- Confirm email


def test_sign_up_emails_a_link_that_confirms_the_address(
    gal: TestClient, engine: Engine, outbox: MemoryMailer
) -> None:
    [message] = outbox.sent
    assert message.to == email_for("gal")
    assert message.subject == "Confirm your Book Vault email"
    assert "http://localhost:8080/confirm-email?token=" in message.body
    # The designed version: a button, and the address itself is never shown.
    [(link, label)] = re.findall(r'<a href="([^"]+)"[^>]*>([^<]+)</a>', message.html)
    assert label == "Confirm email"
    assert link == f"http://localhost:8080/confirm-email?token={token_from(message)}"
    assert "http" not in re.sub(r"<[^>]+>", "", message.html)
    token = token_from(message)
    with Session(engine) as db:
        assert db.scalar(select(EmailConfirmation.token_hash)) != token  # only a hash is kept

    with TestClient(app) as phone:  # not logged in there
        assert confirm(phone, token).status_code == 204
    assert is_verified(gal)
    assert confirm(gal, token).status_code == 204  # a second click is no error


def test_unconfirmed_accounts_can_do_everything(gal: TestClient) -> None:
    book = {"title": "Dune", "author": "Frank Herbert", "genre": "Sci-Fi"}
    assert gal.post("/books", json=book).status_code == 201


def test_wrong_and_expired_links_do_nothing(
    gal: TestClient, engine: Engine, outbox: MemoryMailer
) -> None:
    response = confirm(gal, "made-up")
    assert (response.status_code, response.json()) == (400, {"detail": CONFIRM_INVALID})
    with Session(engine) as db:
        db.execute(update(EmailConfirmation).values(expires_at=_now() - timedelta(seconds=1)))
        db.commit()
    assert confirm(gal, token_from(outbox.sent[0])).status_code == 400
    assert not is_verified(gal)


def test_changing_the_email_starts_over(gal: TestClient, outbox: MemoryMailer) -> None:
    old = token_from(outbox.sent[0])
    assert confirm(gal, old).status_code == 204

    def change(email: str) -> dict[str, Any]:
        payload = {"email": email, "current_password": DEFAULT_PASSWORD}
        return gal.put("/auth/email", json=payload).json()

    assert change(email_for("gal"))["email_verified"] is True  # same address: nothing changes
    assert len(outbox.sent) == 1
    assert change("new@example.com")["email_verified"] is False
    assert outbox.sent[-1].to == "new@example.com"
    assert confirm(gal, old).status_code == 400  # proves the old address, not this one
    assert confirm(gal, token_from(outbox.sent[-1])).status_code == 204
    assert is_verified(gal)


def test_send_again_is_limited_even_when_the_address_changes(
    gal: TestClient, engine: Engine, outbox: MemoryMailer
) -> None:
    for _ in range(CONFIRM_EMAILS_PER_HOUR - 1):  # signing up sent the first
        assert gal.post("/auth/email/confirmation").status_code == 202
    assert gal.post("/auth/email/confirmation").status_code == 429
    payload = {"email": "stranger@example.com", "current_password": DEFAULT_PASSWORD}
    assert gal.put("/auth/email", json=payload).status_code == 200
    assert len(outbox.sent) == CONFIRM_EMAILS_PER_HOUR

    with Session(engine) as db:
        db.execute(update(EmailConfirmation).values(created_at=_now() - timedelta(hours=2)))
        db.commit()
    assert gal.post("/auth/email/confirmation").status_code == 202


def test_send_again_needs_an_unconfirmed_email(
    gal: TestClient, engine: Engine, outbox: MemoryMailer
) -> None:
    confirm(gal, token_from(outbox.sent[0]))
    response = gal.post("/auth/email/confirmation")
    assert (response.status_code, response.json()) == (409, {"detail": ALREADY_CONFIRMED})
    with Session(engine) as db:
        db.execute(update(User).values(email=None, email_verified=False))
        db.commit()
    response = gal.post("/auth/email/confirmation")
    assert (response.status_code, response.json()) == (400, {"detail": NO_EMAIL})
    gal.cookies.clear()
    assert gal.post("/auth/email/confirmation").status_code == 401


def test_a_used_reset_link_confirms_the_email_too(gal: TestClient, outbox: MemoryMailer) -> None:
    gal.post("/auth/password-reset", json={"email": email_for("gal")})
    payload = {"token": token_from(outbox.sent[-1]), "new_password": "another passphrase"}
    assert gal.post("/auth/password-reset/confirm", json=payload).status_code == 204
    gal.post("/auth/login", json={"username": "gal", "password": "another passphrase"})
    assert is_verified(gal)


def test_migrate_adds_email_verified_to_old_users(tmp_path: Path) -> None:
    engine = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    Base.metadata.create_all(bind=engine)
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE users DROP COLUMN email_verified"))
        conn.execute(
            text(
                "INSERT INTO users (id, username, display_name, bio, is_public, password_hash, "
                "email, created_at) VALUES (1, 'old', 'Old', '', 0, 'x', 'old@example.com', "
                "'2026-10-01 10:00:00')"
            )
        )
    assert migrate(engine) == ["users.email_verified"]
    with Session(engine) as db:
        assert db.scalar(select(User.email_verified)) is False
    assert migrate(engine) == []
    engine.dispose()


# ---------------------------------------------------------------------- Delete account


def delete_account(client: TestClient, password: str = DEFAULT_PASSWORD) -> Any:
    return client.post("/auth/delete-account", json={"current_password": password})


def test_delete_account_removes_everything_and_only_theirs(
    make_client: MakeClient, anon_client: TestClient, engine: Engine
) -> None:
    alice, gal = make_client("alice"), make_client("gal")
    book = {"title": "Dune", "author": "Frank Herbert", "genre": "Sci-Fi", "tropes": ["desert"]}
    for client in (alice, gal):
        assert client.post("/books", json=book).status_code == 201
    assert alice.post("/users/gal/follow").status_code < 300
    assert gal.post("/users/alice/follow").status_code < 300
    anon_client.post("/auth/password-reset", json={"email": email_for("gal")})

    response = delete_account(gal)
    assert response.status_code == 204
    assert "bv_session=" in response.headers["set-cookie"]
    assert gal.get("/auth/me").status_code == 401
    login = {"username": "gal", "password": DEFAULT_PASSWORD}
    assert anon_client.post("/auth/login", json=login).status_code == 401
    assert alice.get("/users/gal").status_code == 404

    # Look in every table, so one added later can't be forgotten.
    with Session(engine) as db:
        gone = 2  # gal's id
        checked = 0
        for table in Base.metadata.sorted_tables:
            for column in table.columns:
                if any(fk.target_fullname == "users.id" for fk in column.foreign_keys):
                    left = db.scalar(select(func.count()).where(column == gone))
                    assert left == 0, f"{table.name}.{column.name}"
                    checked += 1
        assert checked >= 6
        links = Base.metadata.tables["book_tropes"]
        assert db.scalar(select(func.count()).select_from(links)) == 1  # alice's
    assert [b["title"] for b in alice.get("/books").json()] == ["Dune"]

    # The name and email are free again, and the new account starts empty.
    again = make_client("gal")
    assert again.get("/books").json() == []
    assert again.get("/users/gal/followers").json() == []


def test_delete_account_needs_the_password(
    make_client: MakeClient, anon_client: TestClient
) -> None:
    gal = make_client("gal")
    response = delete_account(gal, "wrong password")
    assert (response.status_code, response.json()) == (400, {"detail": WRONG_PASSWORD})
    assert gal.get("/auth/me").status_code == 200
    assert delete_account(anon_client).status_code == 401


# -------------------------------------------------------------------------- Statistics


def test_stats_of_an_empty_vault(client: TestClient) -> None:
    assert client.get("/books/stats").json() == {
        "books": 0,
        "read": 0,
        "average_rating": None,
        "favorite_genre": None,
        "genres": [],
        "ratings": [{"rating": r, "books": 0} for r in (5, 4, 3, 2, 1)],
    }


def test_stats_count_only_your_own_books(make_client: MakeClient) -> None:
    gal, other = make_client("gal"), make_client("other")

    def add(client: TestClient, genre: str, is_read: bool, rating: int | None = None) -> None:
        book = {"title": "T", "author": "A", "genre": genre, "is_read": is_read, "rating": rating}
        assert client.post("/books", json=book).status_code == 201

    add(gal, "Fantasy", False)
    add(gal, "Fantasy", False)
    add(gal, "Fantasy", True, 3)
    add(gal, "Mystery", True, 5)
    add(gal, "Mystery", False, 5)
    add(other, "Romance", True, 1)
    assert gal.get("/books/stats").json() == {
        "books": 5,
        "read": 2,
        "average_rating": 4.3,
        "favorite_genre": "Mystery",  # one read each; Mystery is rated higher
        "genres": [
            {"genre": "Fantasy", "books": 3, "read": 1},
            {"genre": "Mystery", "books": 2, "read": 1},
        ],
        "ratings": [
            {"rating": 5, "books": 2},
            {"rating": 4, "books": 0},
            {"rating": 3, "books": 1},
            {"rating": 2, "books": 0},
            {"rating": 1, "books": 0},
        ],
    }


def test_stats_need_a_login(anon_client: TestClient) -> None:
    assert anon_client.get("/books/stats").status_code == 401


# ------------------------------------------------------------------- Change the username


def change_username(client: TestClient, username: str, password: str = DEFAULT_PASSWORD) -> Any:
    return client.put("/auth/username", json={"username": username, "current_password": password})


def log_in(client: TestClient, username: str) -> int:
    data = {"username": username, "password": DEFAULT_PASSWORD}
    return client.post("/auth/login", json=data).status_code


def test_change_username_keeps_everything_else(make_client: MakeClient) -> None:
    gal, mira = make_client("gal"), make_client("mira")
    gal.patch("/users/me", json={"display_name": "Gal A.", "is_public": True})
    book = {"title": "Dune", "author": "Frank Herbert", "genre": "Sci-Fi"}
    assert gal.post("/books", json=book).status_code == 201
    mira.post("/users/gal/follow")

    response = change_username(gal, "  Gal.Reads ")  # tidied up like at sign-up
    assert response.status_code == 200
    assert response.json()["username"] == "gal.reads"
    assert response.json()["display_name"] == "Gal A."

    assert gal.get("/auth/me").json()["username"] == "gal.reads"  # still logged in
    assert len(gal.get("/books").json()) == 1
    assert mira.get("/users/gal").status_code == 404
    assert mira.get("/users/gal.reads").json()["follow_status"] == "following"
    assert log_in(mira, "gal") == 401
    assert log_in(mira, "gal.reads") == 200


def test_untouched_display_name_follows_the_username(make_client: MakeClient) -> None:
    assert change_username(make_client("gal"), "reader1").json()["display_name"] == "reader1"


def test_old_username_is_free_again(make_client: MakeClient) -> None:
    assert change_username(make_client("gal"), "reader1").status_code == 200
    data = {"username": "gal", "email": "other@example.com", "password": DEFAULT_PASSWORD}
    with TestClient(app) as newcomer:
        assert newcomer.post("/auth/register", json=data).status_code == 201


def test_change_username_to_one_in_use(make_client: MakeClient) -> None:
    gal = make_client("gal")
    make_client("mira")
    response = change_username(gal, "MIRA")
    assert response.status_code == 409
    assert response.json() == {"detail": USERNAME_TAKEN}
    assert change_username(gal, "gal").status_code == 200  # your own: fine


def test_change_username_taken_at_the_same_moment(
    make_client: MakeClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    gal = make_client("gal")
    make_client("mira")
    # As if mira signed up just after the check: only the unique index is left.
    monkeypatch.setattr("app.auth._username_taken", lambda *args: False)
    response = change_username(gal, "mira")
    assert response.status_code == 409
    assert response.json() == {"detail": USERNAME_TAKEN}
    assert gal.get("/auth/me").json()["username"] == "gal"


def test_change_username_needs_the_password_a_valid_name_and_a_login(
    make_client: MakeClient, anon_client: TestClient
) -> None:
    gal = make_client("gal")
    response = change_username(gal, "reader1", "wrong password")
    assert response.status_code == 400
    assert response.json() == {"detail": WRONG_PASSWORD}
    response = change_username(gal, "no spaces")
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "username"]
    assert gal.get("/auth/me").json()["username"] == "gal"
    assert change_username(anon_client, "reader1").status_code == 401
