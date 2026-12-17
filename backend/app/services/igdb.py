"""IGDB access, and working out which IGDB entries are really the same game.

IGDB has one entry per release, not per game: "The Last of Us" (PS3), "The Last of Us Remastered"
(PS4) and every Collector's / Digital Deluxe edition are separate ids. They are linked, though, and
those links (not guesses from the title) decide what is "the same game" here:

  same game       editions (version_parent), ports, remasters, and expanded re-releases that keep the
                  title ("Ghost of Tsushima: Director's Cut", "Grand Theft Auto V Enhanced")
  separate game   remakes (Resident Evil 4, 2023), expanded games with a name of their own
                  (Persona 5 Royal), VR versions, DLC, mods, and bundles of several games

The one exception is a bundle that IGDB links to nothing but which has exactly the game's title
(GTA V for PS5): it joins the game by name.
"""
from __future__ import annotations

import asyncio
import os
import re
import time
import unicodedata
from dataclasses import dataclass, field
from typing import Iterable, Optional

from dotenv import load_dotenv
from fastapi import HTTPException

from app.core.cache import TTLCache
from app.core.http import get_client

load_dotenv()

IGDB_CLIENT_ID = os.getenv("IGDB_CLIENT_ID")
IGDB_CLIENT_SECRET = os.getenv("IGDB_CLIENT_SECRET")
if not IGDB_CLIENT_ID or not IGDB_CLIENT_SECRET:
    raise ValueError("IGDB_CLIENT_ID or IGDB_CLIENT_SECRET is not set in environment")

_token: Optional[str] = None
_token_expiry = 0.0


async def get_igdb_token() -> str:
    global _token, _token_expiry
    if _token and time.time() < _token_expiry:
        return _token
    resp = await get_client().post(
        "https://id.twitch.tv/oauth2/token",
        params={"client_id": IGDB_CLIENT_ID, "client_secret": IGDB_CLIENT_SECRET, "grant_type": "client_credentials"},
    )
    if resp.status_code != 200 or not resp.json().get("access_token"):
        raise HTTPException(502, "Failed to fetch IGDB token")
    data = resp.json()
    _token = data["access_token"]
    _token_expiry = time.time() + data.get("expires_in", 0) - 60  # renew a bit earlier
    return _token


async def query_games(body: str) -> list[dict]:
    return await query("games", body)


async def query(endpoint: str, body: str) -> list[dict]:
    """One query to IGDB. Waits and retries when told to slow down (4 requests / second)."""
    headers = {"Client-ID": IGDB_CLIENT_ID, "Authorization": f"Bearer {await get_igdb_token()}"}
    for attempt in range(4):
        resp = await get_client().post(f"https://api.igdb.com/v4/{endpoint}", content=body.encode("utf-8"), headers=headers)
        if resp.status_code != 429:
            break
        await asyncio.sleep(0.5 * (attempt + 1))
    if resp.status_code != 200:
        raise HTTPException(502, "IGDB request failed")
    return resp.json()


def quoted(text: str) -> str:
    """As an IGDB string literal. Quotes and backslashes can't be part of a title search anyway."""
    return '"' + re.sub(r'["\\]', " ", text) + '"'


# --- same game or not -----------------------------------------------------------------------------
BUNDLE, REMASTER, EXPANDED, PORT = 3, 9, 10, 11
ADDONS = {1, 2, 5, 6, 7, 13, 14}  # DLC, expansion, mod, episode, season, pack, update

FIELDS = ("fields id,name,game_type,version_parent,parent_game.name,platforms.name,first_release_date,"
          "hypes,genres.name,rating,total_rating_count,cover.image_id;")

# what a re-release adds to the title: "Enhanced", "Director's Cut", "The Complete Edition"
_RERELEASE = re.compile(r"(?:^| )(?:enhanced|remastered|international|hd|(?:(?:the|game of the year|[a-z0-9]+) )?(?:edition|cut|version))$")


def _words(title: str) -> str:
    plain = unicodedata.normalize("NFKD", title or "").encode("ascii", "ignore").decode().lower().replace("'", "")
    return " ".join(re.findall(r"[a-z0-9]+", plain)) or (title or "").strip().lower()


def _base(title: str) -> str:
    """The title without its re-release suffix."""
    words = _words(title)
    return _RERELEASE.sub("", words).strip() or words


def _parent_id(g: dict) -> Optional[int]:
    """The entry that `g` is just another version of, or None if it is a game of its own."""
    if g.get("version_parent"):
        return g["version_parent"]
    parent = g.get("parent_game")
    if not isinstance(parent, dict):
        return None
    if _words(g["name"]).endswith(" vr"):
        return None
    if g.get("game_type") in (PORT, REMASTER):
        return parent["id"]
    if g.get("game_type") == EXPANDED and _base(g["name"]) == _base(parent.get("name", "")):
        return parent["id"]
    return None


def _ratings(g: dict) -> int:
    return g.get("total_rating_count") or 0


@dataclass
class Family:
    """All known entries of one game."""

    root: dict
    members: list[dict] = field(default_factory=list)

    @property
    def ids(self) -> list[int]:
        return [m["id"] for m in self.members]

    @property
    def primary(self) -> dict:
        """The entry that represents the game: the original, unless a same-titled one is the
        better-known (and so better-documented) one."""
        title = _words(self.root["name"])
        same = [m for m in self.members
                if _words(m["name"]) == title and not m.get("version_parent") and m.get("game_type") != BUNDLE]
        return max([self.root, *same], key=_ratings)

    @property
    def platforms(self) -> dict[int, str]:
        out = {}
        for m in [self.primary, *self.members]:
            for p in m.get("platforms") or []:
                out.setdefault(p["id"], p["name"])
        return out


def _chunks(items: Iterable, size: int = 400):
    items = list(items)
    for i in range(0, len(items), size):
        yield items[i : i + size]


async def _query_all(where: str) -> list[dict]:
    rows: list[dict] = []
    while True:
        page = await query_games(f"{FIELDS} where {where}; sort id asc; limit 500; offset {len(rows)};")
        rows += page
        if len(page) < 500:
            return rows


class _Graph:
    def __init__(self, games: Iterable[dict] = ()):
        self.known: dict[int, dict] = {g["id"]: g for g in games}
        self.parent: dict[int, Optional[int]] = {}
        for g in self.known.values():
            self.parent[g["id"]] = _parent_id(g)

    def add(self, games: Iterable[dict]) -> None:
        for g in games:
            if g["id"] not in self.known:
                self.known[g["id"]] = g
                self.parent[g["id"]] = _parent_id(g)

    async def load(self, ids: Iterable[int]) -> None:
        for chunk in _chunks(sorted(set(ids) - set(self.known))):
            self.add(await _query_all(f"id = ({','.join(map(str, chunk))})"))

    async def climb(self) -> None:
        """Fetch parents until every known entry reaches the original game."""
        tried: set[int] = set()
        while missing := {p for p in self.parent.values() if p and p not in self.known} - tried:
            tried |= missing
            await self.load(missing)

    async def attach_bundles(self) -> None:
        """Unlinked bundles with a game's exact title belong to that game."""
        loose = [g for g in self.known.values() if g.get("game_type") == BUNDLE and not self.parent[g["id"]]]
        if not loose:
            return
        names = {g["name"] for g in loose} | {re.sub(r"\s+(Enhanced|Remastered)$", "", g["name"], flags=re.I) for g in loose}
        for chunk in _chunks(sorted(names), 100):
            listed = ",".join(quoted(n) for n in chunk)
            self.add(await _query_all(f"name = ({listed}) & game_type != {BUNDLE} & version_parent = null"))
        await self.climb()
        for b in loose:
            same = [g for g in self.known.values()
                    if g.get("game_type") not in ADDONS | {BUNDLE} and not g.get("version_parent")
                    and _words(g["name"]) == _base(b["name"])]
            if same:
                self.parent[b["id"]] = max(same, key=_ratings)["id"]

    def root(self, game_id: int) -> int:
        seen = {game_id}
        while (up := self.parent.get(game_id)) and up in self.known and up not in seen:
            game_id = up
            seen.add(up)
        return game_id

    def families(self) -> list[Family]:
        """In the order their first member was added."""
        out: dict[int, Family] = {}
        for gid, g in self.known.items():
            root = self.root(gid)
            out.setdefault(root, Family(self.known[root])).members.append(g)
        return list(out.values())


async def search_families(query: str) -> list[Family]:
    """Search results with the versions of one game folded together, best match first; add-ons last."""
    graph = _Graph(await query_games(f"search {quoted(query)}; {FIELDS} limit 50;"))
    found = set(graph.known)
    await graph.climb()
    await graph.attach_bundles()
    hits = [f for f in graph.families() if found & set(f.ids)]
    return sorted(hits, key=lambda f: f.root.get("game_type") in ADDONS)


async def families_of(ids: Iterable[int]) -> dict[int, Family]:
    """Each IGDB id -> the complete family it belongs to. Ids IGDB no longer has are left out."""
    wanted = set(ids)
    graph = _Graph()
    await graph.load(wanted)
    await graph.climb()
    await graph.attach_bundles()

    roots = {graph.root(i) for i in wanted if i in graph.known}
    done: set[int] = set()
    # editions are never expanded: nothing is a version of a Collector's Edition
    while frontier := {i for i, g in graph.known.items()
                       if not g.get("version_parent") and graph.root(i) in roots} - done:
        done |= frontier
        for chunk in _chunks(sorted(frontier)):
            listed = ",".join(map(str, chunk))
            graph.add(await _query_all(
                f"version_parent = ({listed}) | (parent_game = ({listed}) & game_type = ({REMASTER},{EXPANDED},{PORT}))"))
    for chunk in _chunks(sorted({graph.known[r]["name"] for r in roots}), 100):
        listed = ",".join(quoted(n) for n in chunk)
        graph.add(await _query_all(f"name = ({listed}) & game_type = {BUNDLE} & version_parent = null"))
    await graph.attach_bundles()

    by_root = {f.root["id"]: f for f in graph.families()}
    return {i: by_root[graph.root(i)] for i in wanted if i in graph.known}


async def steam_apps_of(ids: Iterable[int]) -> dict[int, list[str]]:
    """IGDB id -> Steam app ids."""
    out: dict[int, list[str]] = {}
    for chunk in _chunks(sorted(ids), 200):
        offset = 0
        while True:
            rows = await query("external_games", f"fields game,uid; where game = ({','.join(map(str, chunk))}) & "
                                                 f"external_game_source = 1; sort id asc; limit 500; offset {offset};")
            for r in rows:
                if str(r.get("uid", "")).isdigit():
                    out.setdefault(r["game"], []).append(str(r["uid"]))
            if len(rows) < 500:
                break
            offset += 500
    return out


_family_cache = TTLCache(ttl=600, maxsize=256)


async def family_of(igdb_id: int) -> Optional[Family]:
    """One game's family, or None if IGDB doesn't know the id. Cached: the "where did you play it?"
    dialog asks for it first, so adding the game right after doesn't have to."""
    async def load():
        return (await families_of([igdb_id])).get(igdb_id)

    return await _family_cache.get_or_load(igdb_id, load)
