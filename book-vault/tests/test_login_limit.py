"""Limits on wrong passwords (app/login_limit.py) and how POST /auth/login uses them."""

from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app import login_limit
from app.auth import get_login_limiter
from app.login_limit import LOCK_SECONDS, MAX_WRONG, MAX_WRONG_PER_ADDRESS, LoginLimiter
from app.mailer import MemoryMailer
from app.main import app
from tests.conftest import DEFAULT_PASSWORD, email_for

MakeClient = Callable[..., TestClient]


class Clock:
    now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def limiter(clock: Clock) -> LoginLimiter:
    return LoginLimiter(clock=clock)


def login(client: TestClient, password: str, username: str = "gal") -> Any:
    return client.post("/auth/login", json={"username": username, "password": password})


def test_locks_after_several_wrong_passwords_then_opens_again(
    limiter: LoginLimiter, clock: Clock
) -> None:
    assert [limiter.begin("gal", "a") for _ in range(MAX_WRONG)] == [0] * MAX_WRONG
    assert limiter.begin("gal", "a") == LOCK_SECONDS
    clock.now += LOCK_SECONDS - 1
    assert limiter.begin("gal", "a") == 1  # trying while locked doesn't extend the wait
    clock.now += 1
    assert limiter.begin("gal", "a") == 0


def test_other_addresses_and_usernames_are_not_locked(limiter: LoginLimiter) -> None:
    for _ in range(MAX_WRONG):
        limiter.begin("gal", "attacker")
    assert limiter.begin("gal", "home") == 0
    assert limiter.begin("mira", "attacker") == 0


def test_one_address_trying_many_usernames(limiter: LoginLimiter) -> None:
    for i in range(MAX_WRONG_PER_ADDRESS):
        assert limiter.begin(f"user{i}", "attacker") == 0
    assert limiter.begin("someone-new", "attacker") > 0
    assert limiter.begin("someone-new", "home") == 0


def test_correct_logins_never_add_up(limiter: LoginLimiter) -> None:
    for _ in range(MAX_WRONG_PER_ADDRESS * 2):
        assert limiter.begin("gal", "a") == 0
        limiter.succeeded("gal", "a")
    limiter.succeeded("gal", "never seen")  # harmless


def test_old_entries_are_forgotten(
    limiter: LoginLimiter, clock: Clock, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(login_limit, "CLEAN_UP_AT", 10)
    for i in range(10):
        limiter.begin(f"user{i}", f"address{i}")
    clock.now += LOCK_SECONDS
    limiter.begin("gal", "a")
    assert len(limiter._pairs) == len(limiter._addresses) == 1


@pytest.mark.parametrize("username", ["gal", "nobody"])
def test_login_answers_429(
    make_client: MakeClient, anon_client: TestClient, clock: Clock, username: str
) -> None:
    """The same for a username that doesn't exist, so the limit gives nothing away."""
    make_client("gal")
    limiter = LoginLimiter(clock=clock)
    app.dependency_overrides[get_login_limiter] = lambda: limiter
    for _ in range(MAX_WRONG):
        assert login(anon_client, "wrong password", username).status_code == 401
    # Even the right password has to wait now; upper case doesn't get around it.
    response = login(anon_client, DEFAULT_PASSWORD, username.upper())
    assert response.status_code == 429
    assert response.json() == {
        "detail": "Too many wrong passwords. Try again in 5 minutes, or reset your password."
    }
    assert response.headers["retry-after"] == str(LOCK_SECONDS)

    clock.now += LOCK_SECONDS - 60
    assert "in 1 minute, or" in login(anon_client, DEFAULT_PASSWORD, username).json()["detail"]
    clock.now += 60
    expected = 200 if username == "gal" else 401
    assert login(anon_client, DEFAULT_PASSWORD, username).status_code == expected


def test_a_correct_login_starts_the_count_again(
    make_client: MakeClient, anon_client: TestClient
) -> None:
    make_client("gal")
    for _ in range(3):
        for _ in range(MAX_WRONG - 1):
            assert login(anon_client, "wrong password").status_code == 401
        assert login(anon_client, DEFAULT_PASSWORD).status_code == 200


def test_resetting_the_password_unlocks_the_account(
    make_client: MakeClient, anon_client: TestClient, outbox: MemoryMailer
) -> None:
    make_client("gal")
    for _ in range(MAX_WRONG):
        login(anon_client, "wrong password")
    assert login(anon_client, "wrong password").status_code == 429

    anon_client.post("/auth/password-reset", json={"email": email_for("gal")})
    token = outbox.sent[-1].body.split("token=")[1].split()[0]
    body = {"token": token, "new_password": "a brand new password"}
    assert anon_client.post("/auth/password-reset/confirm", json=body).status_code == 204
    assert login(anon_client, "a brand new password").status_code == 200
