"""Passwords, login sessions and the FastAPI dependencies that protect every route.

* Passwords: scrypt (Python standard library, no extra dependency), random salt per password,
  stored as "scrypt$n$r$p$salt$hash". Checked off the event loop and in constant time.
* Sessions: a random 256-bit token is handed to the browser once; the database only keeps its
  SHA-256. Sessions last SESSION_DAYS and are extended while in use, so you stay logged in as
  long as you keep using the app. Changing / resetting a password ends the other sessions.
* Brute force: after 5 wrong passwords for a username, that username is locked for 5 minutes.
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import secrets
import time
from datetime import timedelta
from typing import Optional

from beanie import PydanticObjectId
from fastapi import Depends, HTTPException, Request, status

from app.models.catalog import utcnow
from app.models.user import Session, User

SESSION_DAYS = 90
_EXTEND_AFTER = timedelta(days=1)  # write last_seen / expiry at most once a day per session

_N, _R, _P = 2**14, 8, 1  # ~16 MB, ~50 ms per hash


# --- passwords ----------------------------------------------------------------------------------
def _scrypt(password: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, n=n, r=r, p=p, maxmem=64 * 1024 * 1024, dklen=32)


def _b64(b: bytes) -> str:
    return base64.b64encode(b).decode()


def hash_password_sync(password: str) -> str:
    salt = secrets.token_bytes(16)
    return f"scrypt${_N}${_R}${_P}${_b64(salt)}${_b64(_scrypt(password, salt, _N, _R, _P))}"


def verify_password_sync(password: str, stored: str) -> bool:
    try:
        algo, n, r, p, salt, digest = stored.split("$")
        if algo != "scrypt":
            return False
        expected = base64.b64decode(digest)
        return hmac.compare_digest(_scrypt(password, base64.b64decode(salt), int(n), int(r), int(p)), expected)
    except Exception:
        return False


async def hash_password(password: str) -> str:
    return await asyncio.to_thread(hash_password_sync, password)


async def verify_password(password: str, stored: str) -> bool:
    return await asyncio.to_thread(verify_password_sync, password, stored)


# Checked against when the username doesn't exist, so a wrong username takes as long as a wrong
# password (no way to probe which usernames exist by timing).
_DUMMY_HASH = hash_password_sync(secrets.token_hex(16))

MIN_PASSWORD = 8
MAX_PASSWORD = 200


def check_password_rules(password: str) -> None:
    if not isinstance(password, str) or len(password) < MIN_PASSWORD:
        raise HTTPException(422, f"Password must be at least {MIN_PASSWORD} characters.")
    if len(password) > MAX_PASSWORD:
        raise HTTPException(422, f"Password must be at most {MAX_PASSWORD} characters.")


# --- login throttling ---------------------------------------------------------------------------
_MAX_FAILS = 5
_LOCK_SECONDS = 300
_fails: dict[str, tuple[int, float]] = {}  # username -> (failures, locked_until)


def check_not_locked(username: str) -> None:
    _, until = _fails.get(username, (0, 0.0))
    if until > time.monotonic():
        wait = int(until - time.monotonic()) + 1
        raise HTTPException(429, f"Too many wrong passwords. Try again in {max(1, wait // 60)} min." if wait > 60
                            else f"Too many wrong passwords. Try again in {wait} s.")


def record_failure(username: str) -> None:
    count, _ = _fails.get(username, (0, 0.0))
    count += 1
    if count >= _MAX_FAILS:
        _fails[username] = (0, time.monotonic() + _LOCK_SECONDS)
    else:
        _fails[username] = (count, 0.0)
    if len(_fails) > 10_000:  # never grows without bound
        _fails.clear()


def record_success(username: str) -> None:
    _fails.pop(username, None)


# --- sessions -----------------------------------------------------------------------------------
def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def create_session(user: User) -> str:
    token = secrets.token_urlsafe(32)
    now = utcnow()
    await Session(token_hash=_hash_token(token), user_id=user.id, created_at=now, last_seen_at=now,
                  expires_at=now + timedelta(days=SESSION_DAYS)).insert()
    return token


async def end_session(token: str) -> None:
    await Session.find(Session.token_hash == _hash_token(token)).delete()


async def end_sessions_of(user_id: PydanticObjectId, except_token: Optional[str] = None) -> None:
    query = {"user_id": user_id}
    if except_token:
        query["token_hash"] = {"$ne": _hash_token(except_token)}
    await Session.find(query).delete()


def bearer_token(request: Request) -> Optional[str]:
    header = request.headers.get("authorization", "")
    scheme, _, token = header.partition(" ")
    return token.strip() if scheme.lower() == "bearer" and token.strip() else None


_UNAUTHORIZED = HTTPException(
    status.HTTP_401_UNAUTHORIZED, "Not logged in", headers={"WWW-Authenticate": "Bearer"}
)


async def current_user(request: Request) -> User:
    """Dependency: the logged-in user, or 401. FastAPI caches it per request, so using it both on
    a router and in an endpoint costs one lookup."""
    token = bearer_token(request)
    if not token:
        raise _UNAUTHORIZED
    session = await Session.find_one(Session.token_hash == _hash_token(token))
    now = utcnow()
    if not session or session.expires_at <= now:
        raise _UNAUTHORIZED
    user = await User.get(session.user_id)
    if not user:
        raise _UNAUTHORIZED
    if now - session.last_seen_at > _EXTEND_AFTER:  # sliding expiry
        await session.set({"last_seen_at": now, "expires_at": now + timedelta(days=SESSION_DAYS)})
    request.state.user = user
    return user


async def admin_user(user: User = Depends(current_user)) -> User:
    if not user.is_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Admins only")
    return user
