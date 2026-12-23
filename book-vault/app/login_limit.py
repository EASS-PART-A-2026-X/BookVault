"""Slows down password guessing on POST /auth/login.

- After MAX_WRONG wrong passwords for one username from one address, that pair has to
  wait LOCK_SECONDS. Someone else's guesses from another address never lock you out.
- After MAX_WRONG_PER_ADDRESS wrong passwords from one address, whatever the usernames,
  that address waits too: this stops trying one common password on many accounts.

Unknown usernames count the same way, so the limit doesn't reveal who has an account.
A correct login, or resetting the password by email, clears the username's count.

The counts live in this process's memory: one backend instance (as in Compose), and they
reset when it restarts. Several instances would need a shared store.
"""

import math
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TypeVar

MAX_WRONG = 5
MAX_WRONG_PER_ADDRESS = 30
LOCK_SECONDS = 5 * 60
# Forget expired entries once there are this many, so the memory can't grow forever.
CLEAN_UP_AT = 1000

_Key = TypeVar("_Key")


@dataclass
class _Count:
    wrong: int = 0
    last: float = 0.0


@dataclass
class LoginLimiter:
    clock: Callable[[], float] = time.monotonic
    _pairs: dict[tuple[str, str], _Count] = field(default_factory=dict, init=False)
    _addresses: dict[str, _Count] = field(default_factory=dict, init=False)
    _lock: threading.Lock = field(default_factory=threading.Lock, init=False)

    def begin(self, username: str, address: str) -> int:
        """Count an attempt as wrong before the password is checked, so many guesses sent
        at once can't slip through. Returns 0, or the seconds to wait (not counted)."""
        with self._lock:
            now = self.clock()
            if len(self._pairs) + len(self._addresses) >= CLEAN_UP_AT:
                self._forget_expired(now)
            pair = self._current(self._pairs, (username, address), now)
            everyone = self._current(self._addresses, address, now)
            waits = [
                count.last + LOCK_SECONDS - now
                for count, limit in ((pair, MAX_WRONG), (everyone, MAX_WRONG_PER_ADDRESS))
                if count.wrong >= limit
            ]
            if waits:
                return max(1, math.ceil(max(waits)))
            for count in (pair, everyone):
                count.wrong += 1
                count.last = now
            return 0

    def succeeded(self, username: str, address: str) -> None:
        """The password was right: take back this attempt and clear the username's count."""
        with self._lock:
            self._pairs.pop((username, address), None)
            everyone = self._addresses.get(address)
            if everyone is not None:
                everyone.wrong = max(0, everyone.wrong - 1)

    def forget(self, username: str) -> None:
        """The password was reset: the owner can log in at once."""
        with self._lock:
            for key in [key for key in self._pairs if key[0] == username]:
                del self._pairs[key]

    @staticmethod
    def _current(counts: dict[_Key, _Count], key: _Key, now: float) -> _Count:
        count = counts.get(key)
        if count is None or now - count.last >= LOCK_SECONDS:
            count = counts[key] = _Count(last=now)
        return count

    def _forget_expired(self, now: float) -> None:
        self._pairs = {k: c for k, c in self._pairs.items() if now - c.last < LOCK_SECONDS}
        self._addresses = {k: c for k, c in self._addresses.items() if now - c.last < LOCK_SECONDS}
