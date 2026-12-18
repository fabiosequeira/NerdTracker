"""What every trophy service has to be able to do."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable, Optional

import httpx

from app.core.game_systems import SYSTEMS
from app.core.http import get_client
from app.models.trophies import Earned, Title, TrophyInfo


class ServiceError(Exception):
    """Something went wrong; the message is shown to the user."""


class LoginExpired(ServiceError):
    """The user has to connect the account again."""


class Unreachable(ServiceError):
    """A device that is often off (a console) didn't answer. Not an error: tried again later."""


@dataclass
class Account:
    id: str
    name: str
    secret: dict = field(default_factory=dict)
    # set when the account is stored: saves a login that the service renewed
    save_secret: Optional[Callable[[dict], Awaitable[None]]] = None


@dataclass
class Fetched:
    name: str
    trophies: Optional[list[TrophyInfo]]  # None = keep the known ones
    earned: list[Earned]
    rarity: dict[str, float] = field(default_factory=dict)  # with trophies=None: current percentages
    # the list lacks things a full source has (icons, percentages): stored only while nothing better is
    partial: bool = False


class Service:
    name: str
    label: str
    needs_secret = True
    pause = 1.0  # seconds between games during a background sync
    sync_every = 6 * 3600  # seconds between background syncs
    retry_after = 30 * 60  # seconds before a failed one is tried again
    sometimes_offline = False  # a device that is mostly off: may be connected while it doesn't answer

    @property
    def sets(self) -> str:
        """Whose trophy lists these are (the key prefix of TrophySet): usually its own."""
        return self.name

    def same_account(self, old_id: str, new_id: str) -> bool:
        """Whether a reconnected account is still the same one (else its saved progress goes)."""
        return old_id == new_id

    @property
    def systems(self) -> list[str]:
        return [s.key for s in SYSTEMS if s.achievements == self.name]

    def unavailable(self) -> Optional[str]:
        """Why nobody can connect this service on this server, or None."""
        return None

    async def connect(self, fields: dict[str, str]) -> Account:
        raise NotImplementedError

    async def titles(self, account: Account) -> list[Title]:
        """The games this account has."""
        raise NotImplementedError

    async def options(self, account: Account, system: str, titles: list[Title]) -> list[Title]:
        """What a game played on `system` can be linked to."""
        return [t for t in titles if system in t.systems]

    async def fetch(self, account: Account, title: Title, known: bool) -> Fetched:
        """One game's trophies and what this account earned. `known`: the list itself is already stored
        and recent, so it may be left out."""
        raise NotImplementedError


async def get_json(label: str, url: str, *, params: Any = None, headers: Any = None) -> tuple[int, Any]:
    """(status, parsed body or None). Never lets an exception out that could contain the URL: for some
    services that has the user's key in it."""
    try:
        resp = await get_client().get(url, params=params, headers=headers, timeout=25)
    except httpx.HTTPError:
        raise ServiceError(f"Couldn't reach {label}. It will be tried again later.") from None
    if resp.status_code == 429:
        raise ServiceError(f"{label} asked us to slow down. It will be tried again later.")
    if resp.status_code >= 500:
        raise ServiceError(f"{label} is having problems right now. It will be tried again later.")
    try:
        return resp.status_code, resp.json()
    except ValueError:
        return resp.status_code, None


def parse_time(text: Optional[str]) -> Optional[datetime]:
    """ISO / 'YYYY-MM-DD HH:MM:SS' (UTC) -> naive UTC, as Mongo stores it."""
    if not text:
        return None
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt.astimezone(timezone.utc).replace(tzinfo=None) if dt.tzinfo else dt


def unix(dt: Optional[datetime]) -> int:
    return int(dt.replace(tzinfo=timezone.utc).timestamp()) if dt else 0


def from_unix(seconds: Optional[int]) -> Optional[datetime]:
    return datetime.fromtimestamp(seconds, timezone.utc).replace(tzinfo=None) if seconds else None
