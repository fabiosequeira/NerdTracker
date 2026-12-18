"""A jailbroken PS4, read over GoldHEN's FTP server.

The console keeps every trophy in one SQLite file, /user/home/<user>/trophy/db/trophy_local.db: the
games (by their PSN id, NPWR12345_00), every trophy with name, description, grade and DLC group, and
what was earned when. The server (never the browser: the console is on the home network) downloads
that file whenever the console answers, which is only while it is on and GoldHEN's FTP is enabled.

The ids are PSN's own, so these trophies land in the same sets as the PSN account's: PSN adds icons
and how many players have each trophy, the console adds what it earned offline. A set only the
console knows has no icons or percentages (they aren't in the file) and is replaced as soon as PSN
has it (`Fetched.partial`).
"""
from __future__ import annotations

import asyncio
import ftplib
import ipaddress
import os
import re
import sqlite3
import tempfile
import time
from dataclasses import dataclass
from typing import Optional

from app.models.trophies import Earned, Title, TrophyInfo
from app.services.trophies.base import Account, Fetched, Service, ServiceError, Unreachable, parse_time, unix

DB_PATH = "/user/home/{user}/trophy/db/trophy_local.db"
DEFAULT_PORT = 2121
TIMEOUT = 6  # seconds; a console that is off doesn't answer at all
MAX_SIZE = 64 * 1024 * 1024
GRADES = {1: "platinum", 2: "gold", 3: "silver", 4: "bronze"}
NEVER = "0001-01-01"  # what the console writes for "no time"
USER = re.compile(r"[0-9a-f]{8}")


@dataclass
class Where:
    host: str
    port: int
    user: str

    @property
    def id(self) -> str:
        return f"{self.user}@{self.host}:{self.port}"

    @classmethod
    def parse(cls, account_id: str) -> "Where":
        user, _, address = account_id.partition("@")
        host, _, port = address.rpartition(":")
        return cls(host, int(port), user)


def _host(text: str) -> tuple[str, int]:
    """'192.168.1.50' or '192.168.1.50:2121'. Only addresses on a home network: this makes the server
    connect somewhere, so it must not be pointed at the internet or at the server itself."""
    host, _, port = text.strip().partition(":")
    try:
        ip = ipaddress.IPv4Address(host)
    except ValueError:
        raise ServiceError("Enter the PS4's IP address, for example 192.168.1.50 (Settings > Network > View Connection Status).") from None
    if not ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_unspecified:
        raise ServiceError("That isn't an address on your home network. It usually starts with 192.168. or 10.")
    if port and not (port.isdigit() and 0 < int(port) < 65536):
        raise ServiceError("The port has to be a number, usually 2121.")
    return str(ip), int(port) if port else DEFAULT_PORT


# --- talking to the console (blocking: run in a thread) ----------------------------------------------
def _open(where: Where) -> ftplib.FTP:
    ftp = ftplib.FTP(timeout=TIMEOUT)
    try:
        ftp.connect(where.host, where.port)
        ftp.login()  # GoldHEN accepts anyone
    except (OSError, EOFError, ftplib.Error):
        ftp.close()
        raise Unreachable("Couldn't reach the PS4. It's tried again every 10 minutes while the console is on.") from None
    return ftp


def _users(where: Where) -> list[str]:
    ftp = _open(where)
    try:
        return sorted(n for n in (os.path.basename(p.rstrip("/")) for p in ftp.nlst("/user/home")) if USER.fullmatch(n))
    except (OSError, EOFError, ftplib.Error):
        raise ServiceError("The PS4 answered, but its user folders couldn't be listed.") from None
    finally:
        ftp.close()


def _download(where: Where) -> bytes:
    ftp = _open(where)
    chunks: list[bytes] = []
    size = 0

    def keep(chunk: bytes) -> None:
        nonlocal size
        size += len(chunk)
        if size > MAX_SIZE:
            raise ServiceError("The PS4's trophy file is unexpectedly big.")
        chunks.append(chunk)

    try:
        ftp.retrbinary("RETR " + DB_PATH.format(user=where.user), keep)
    except ftplib.error_perm:
        raise ServiceError(f"There's no trophy file for user {where.user} on that PS4. Check the user folder.") from None
    except (OSError, EOFError, ftplib.Error):
        raise Unreachable("The PS4 stopped answering while its trophies were being copied.") from None
    finally:
        ftp.close()
    return b"".join(chunks)


# --- reading the file --------------------------------------------------------------------------------
@dataclass
class Library:
    titles: list[Title]
    trophies: dict[str, list[TrophyInfo]]
    earned: dict[str, list[Earned]]


def _time(*texts: Optional[str]):
    for text in texts:
        if text and not text.startswith(NEVER):
            return parse_time(text)
    return None


def read_library(data: bytes) -> Library:
    """The trophy file -> what the console knows. Raises ServiceError for anything that isn't one."""
    fd, path = tempfile.mkstemp(suffix=".db")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            return _read(db)
        except sqlite3.Error:
            raise ServiceError("The PS4's trophy file couldn't be read. It's tried again later.") from None
        finally:
            db.close()
    finally:
        os.unlink(path)


def _read(db: sqlite3.Connection) -> Library:
    titles: list[Title] = []
    for row in db.execute("SELECT trophy_title_id, title, time_last_update, time_last_unlocked FROM tbl_trophy_title"):
        set_id, name, updated, unlocked = row
        if set_id:
            stamp = max(unix(_time(updated)), unix(_time(unlocked)))
            titles.append(Title(set_id=set_id, name=(name or set_id).strip(), systems=["ps4"], activity=stamp))

    groups = {(t, g): (name or "DLC").strip() for t, g, name in
              db.execute("SELECT trophy_title_id, groupid, title FROM tbl_trophy_group WHERE groupid >= 0")}
    trophies: dict[str, list[TrophyInfo]] = {}
    earned: dict[str, list[Earned]] = {}
    rows = db.execute("SELECT trophy_title_id, trophyid, groupid, unlocked, time_unlocked, time_unlocked_uc, grade, hidden,"
                      " title, description FROM tbl_trophy_flag ORDER BY trophy_title_id, trophyid")
    for set_id, tid, group, unlocked, at, at_uc, grade, hidden, name, description in rows:
        trophies.setdefault(set_id, []).append(TrophyInfo(
            id=str(tid), name=(name or f"Trophy {tid}").strip(), description=(description or "").strip(),
            hidden=bool(hidden), grade=GRADES.get(grade),
            group="" if group is None or group < 0 else groups.get((set_id, group), "DLC"),
        ))
        if unlocked:
            earned.setdefault(set_id, []).append(Earned(id=str(tid), at=_time(at, at_uc)))
    return Library(titles, trophies, earned)


# --- the service -------------------------------------------------------------------------------------
class PS4(Service):
    name = "ps4"
    label = "PS4 (GoldHEN)"
    sets = "psn"  # its games are PSN's
    needs_secret = False
    sometimes_offline = True
    pause = 0.0  # nothing is asked per game
    sync_every = 9 * 60  # seconds: look whenever the background loop comes by (every 10 minutes)
    retry_after = 9 * 60

    def __init__(self) -> None:
        self._cache: dict[str, tuple[float, Library]] = {}  # account id -> (when, file), for one sync

    @property
    def systems(self) -> list[str]:
        return ["ps4"]

    def same_account(self, old_id: str, new_id: str) -> bool:
        return Where.parse(old_id).user == Where.parse(new_id).user  # a new IP address is still the same console user

    async def connect(self, fields):
        host, port = _host(fields.get("address", ""))
        if p := fields.get("port", "").strip():
            host, port = _host(f"{host}:{p}")
        user = fields.get("user", "").strip().lower()
        if user and not USER.fullmatch(user):
            raise ServiceError("The user folder is 8 letters and digits, like 1a2b3c4d (from /user/home/ on the console).")
        if not user:
            try:
                users = await asyncio.to_thread(_users, Where(host, port, ""))
            except Unreachable:
                raise ServiceError("Couldn't reach the PS4 to find your user folder. Turn it on with GoldHEN's FTP server "
                                   "enabled, or enter the user folder yourself.") from None
            if not users:
                raise ServiceError("No users found on that PS4.")
            if len(users) > 1:
                raise ServiceError(f"This PS4 has several users ({', '.join(users)}). Enter yours as the user folder.")
            user = users[0]
        where = Where(host, port, user)
        return Account(id=where.id, name=f"User {user} at {host}")

    async def _library(self, account: Account, fresh: bool) -> Library:
        cached = self._cache.get(account.id)
        if cached and not fresh and time.monotonic() - cached[0] < 15 * 60:
            return cached[1]
        library = read_library(await asyncio.to_thread(_download, Where.parse(account.id)))
        self._cache[account.id] = (time.monotonic(), library)
        return library

    async def titles(self, account):
        return (await self._library(account, fresh=True)).titles

    async def fetch(self, account, title, known):
        library = await self._library(account, fresh=False)
        trophies = library.trophies.get(title.set_id)
        # a game the console doesn't have: nothing to say about it
        return Fetched(title.name, None if known or not trophies else trophies,
                       library.earned.get(title.set_id, []), partial=True)
