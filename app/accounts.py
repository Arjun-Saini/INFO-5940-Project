"""Sign-up and sign-in with a username and password, stored in the local database.

Passwords are hashed with scrypt and a random salt, and compared in constant time. A username
that does not exist costs the same hashing work as a wrong password, so the time taken does not
tell which it was. After too many failed attempts a username is locked for a short while.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets
import threading
import time
import uuid

from app.db import accounts_repo
from app.errors import UserFacingError
from app.models.accounts import Account

USERNAME = re.compile(r"^[a-z0-9][a-z0-9._-]{2,31}$")
MIN_PASSWORD, MAX_PASSWORD = 8, 128
MAX_FAILURES, LOCK_SECONDS = 5, 60
# scrypt cost: about 50 ms on a laptop. Stored with the hash, so it can be raised later.
N, R, P = 2**14, 8, 1
_DUMMY = "scrypt$16384$8$1$AAAAAAAAAAAAAAAAAAAAAA==$" + "A" * 44
WRONG = "That username and password don't match."

_failures: dict[str, list[float]] = {}
_lock = threading.Lock()


def normalize(username: str) -> str:
    return username.strip().lower()


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=N, r=R, p=P, dklen=32)
    encode = base64.b64encode
    return f"scrypt${N}${R}${P}${encode(salt).decode()}${encode(digest).decode()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, n, r, p, salt, digest = stored.split("$")
        expected = base64.b64decode(digest)
        actual = hashlib.scrypt(
            password.encode(), salt=base64.b64decode(salt), n=int(n), r=int(r), p=int(p),
            dklen=len(expected),
        )  # fmt: skip
    except ValueError:
        return False
    return hmac.compare_digest(actual, expected)


def sign_up(username: str, password: str, confirm: str, session_id: str | None = None) -> Account:
    """A new account. With `session_id`, it takes over that (guest) session and what it holds."""
    name = normalize(username)
    if not USERNAME.match(name):
        raise UserFacingError(
            "Choose a username of 3 to 32 letters, digits, dots, dashes or underscores, "
            "starting with a letter or digit."
        )
    if not MIN_PASSWORD <= len(password) <= MAX_PASSWORD:
        raise UserFacingError(f"Choose a password of {MIN_PASSWORD} to {MAX_PASSWORD} characters.")
    if password != confirm:
        raise UserFacingError("The two passwords don't match.")
    session_id = session_id or str(uuid.uuid4())
    if accounts_repo.owner(session_id) is not None:
        raise UserFacingError("This work already belongs to an account. Sign in to it instead.")
    if not accounts_repo.create(name, hash_password(password), session_id):
        raise UserFacingError("That username is taken. Choose another, or sign in.")
    return Account(username=name, session_id=session_id)


def sign_in(username: str, password: str) -> Account:
    name = normalize(username)
    _check_not_locked(name)
    row = accounts_repo.find(name) if USERNAME.match(name) else None
    # Hash even when there is no such account, so the time taken doesn't reveal it.
    if not verify_password(password, row["password_hash"] if row else _DUMMY) or row is None:
        _record_failure(name)
        raise UserFacingError(WRONG)
    with _lock:
        _failures.pop(name, None)
    return Account(username=row["username"], session_id=row["session_id"])


def _check_not_locked(name: str) -> None:
    now = time.monotonic()
    with _lock:
        recent = [t for t in _failures.get(name, []) if now - t < LOCK_SECONDS]
        _failures[name] = recent
    if len(recent) >= MAX_FAILURES:
        raise UserFacingError("Too many attempts. Wait a minute, then try again.")


def _record_failure(name: str) -> None:
    with _lock:
        _failures.setdefault(name, []).append(time.monotonic())
