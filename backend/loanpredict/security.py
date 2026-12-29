"""Passwords, sign-in sessions and limits on guessing."""

import base64
import hashlib
import hmac
import secrets
import threading
import time
from collections import defaultdict, deque
from datetime import timedelta
from typing import Annotated

from fastapi import Cookie, Depends, HTTPException, Request, Response
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from . import config
from .db import Login, User, get_db, now

COOKIE = "loanpredict_session"
_COST = {"n": 2**14, "r": 8, "p": 5}


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, **_COST)
    return "scrypt$" + base64.b64encode(salt).decode() + "$" + base64.b64encode(digest).decode()


# Checked when the email is unknown, so that answer takes as long as a wrong password.
_NOBODY = hash_password(secrets.token_hex(8))


def check_password(password: str, stored: str | None) -> bool:
    _, salt, digest = (stored or _NOBODY).split("$")
    actual = hashlib.scrypt(password.encode(), salt=base64.b64decode(salt), **_COST)
    return hmac.compare_digest(actual, base64.b64decode(digest)) and stored is not None


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def start_session(db: Session, user: User, request: Request, response: Response) -> None:
    token = secrets.token_urlsafe(32)
    life = timedelta(hours=config.GUEST_HOURS) if user.guest else timedelta(days=config.SESSION_DAYS)
    db.execute(delete(Login).where(Login.expires_at < now()))
    db.add(Login(token_hash=_hash_token(token), user_id=user.id, expires_at=now() + life))
    db.commit()
    https = request.headers.get("x-forwarded-proto", request.url.scheme) == "https"
    response.set_cookie(COOKIE, token, max_age=int(life.total_seconds()), httponly=True, samesite="lax", secure=https)


def end_session(db: Session, token: str | None, response: Response) -> None:
    if token:
        db.execute(delete(Login).where(Login.token_hash == _hash_token(token)))
        db.commit()
    response.delete_cookie(COOKIE)


def end_other_sessions(db: Session, user: User, token: str | None) -> None:
    db.execute(delete(Login).where(Login.user_id == user.id, Login.token_hash != _hash_token(token or "")))
    db.commit()


SessionToken = Annotated[str | None, Cookie(alias=COOKIE)]


def current_user(token: SessionToken = None, db: Session = Depends(get_db)) -> User:
    if token:
        user = db.scalar(select(User).join(Login).where(Login.token_hash == _hash_token(token), Login.expires_at > now()))
        if user:
            return user
    raise HTTPException(401, "Please sign in")


class Limiter:
    """Counts events per key in a sliding window, in memory."""

    def __init__(self, limit: int, seconds: int):
        self.limit, self.seconds = limit, seconds
        self.events: dict[str, deque] = defaultdict(deque)
        self.lock = threading.Lock()

    def _recent(self, key: str) -> deque:
        events = self.events[key]
        while events and events[0] < time.monotonic() - self.seconds:
            events.popleft()
        return events

    def check(self, key: str) -> None:
        with self.lock:
            events = self._recent(key)
            if len(events) >= self.limit:
                minutes = max(1, round((events[0] + self.seconds - time.monotonic()) / 60))
                raise HTTPException(429, f"Too many attempts. Try again in {minutes} minute{'s' if minutes > 1 else ''}.")
            if not events:
                del self.events[key]

    def add(self, key: str) -> None:
        with self.lock:
            self._recent(key).append(time.monotonic())

    def clear(self, key: str) -> None:
        with self.lock:
            self.events.pop(key, None)


wrong_passwords = Limiter(10, 15 * 60)
new_accounts = Limiter(20, 60 * 60)


def client(request: Request) -> str:
    # Behind a proxy, the last address in this header is the one the proxy itself saw.
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[-1].strip()
    return forwarded or (request.client.host if request.client else "unknown")
