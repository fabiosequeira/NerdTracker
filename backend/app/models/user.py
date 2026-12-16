"""Accounts and login sessions."""
from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional

import pymongo
from beanie import Document, PydanticObjectId
from pydantic import Field, field_serializer
from pymongo import IndexModel

from app.models.catalog import utcnow


# The home page's tabs (same keys as LIBRARY in frontend/src/lib/library.ts).
LibraryTab = Literal["movies", "shows", "documentaries", "anime", "games", "comics", "manga", "books", "audiobooks"]


class User(Document):
    username: str  # lower-case, unique; what you log in with
    display_name: str
    password_hash: str
    is_admin: bool = False
    # The account created from .env on first start (you). Nobody can delete it or take its admin
    # rights away, so the app can never end up without its original administrator.
    is_owner: bool = False
    avatar_version: Optional[int] = None  # None = no picture; bumped on every upload (cache busting)
    # Tabs this user switched off in their settings. Storing the hidden ones (not the visible ones)
    # means everything is on for new users, for accounts from before this existed, and for future tabs.
    hidden_tabs: list[str] = []
    created_at: datetime = Field(default_factory=utcnow)
    password_changed_at: datetime = Field(default_factory=utcnow)

    class Settings:
        name = "users"
        indexes = [IndexModel([("username", pymongo.ASCENDING)], unique=True)]

    @field_serializer("created_at", "password_changed_at")
    def _utc(self, v: Optional[datetime]):
        return v.isoformat() + "Z" if v and v.tzinfo is None else (v.isoformat() if v else None)


class Session(Document):
    """A login. The browser holds a random token; only its SHA-256 is stored here, so a leaked
    database (or backup) can't be used to log in."""

    token_hash: str
    user_id: PydanticObjectId
    created_at: datetime = Field(default_factory=utcnow)
    last_seen_at: datetime = Field(default_factory=utcnow)
    expires_at: datetime

    class Settings:
        name = "sessions"
        indexes = [
            IndexModel([("token_hash", pymongo.ASCENDING)], unique=True),
            "user_id",
            # Mongo deletes expired sessions by itself
            IndexModel([("expires_at", pymongo.ASCENDING)], expireAfterSeconds=0),
        ]
