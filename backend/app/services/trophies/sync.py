"""Connects library games to the services and keeps trophies up to date.

Nothing here runs because somebody looks at a page: pages read what is stored. It runs
  * in the background, for every connected account, every few hours (only games that changed);
  * for one game, when the user opens its trophies for the first time or asks for a refresh.
"""
from __future__ import annotations

import asyncio
from collections import defaultdict
from datetime import timedelta
from typing import Iterable, Optional

from fastapi import HTTPException

from app.core.listing import _raw_collection
from app.core.secrets import decrypt, encrypt
from app.models.catalog import utcnow
from app.models.game import Game, TrophyLink
from app.models.trophies import Connection, Title, TrophyProgress, TrophySet
from app.services.igdb import families_of, steam_apps_of
from app.services.trophies.base import Account, LoginExpired, Service, ServiceError, Unreachable
from app.services.trophies.matching import find
from app.services.trophies.ps4 import PS4
from app.services.trophies.psn import PSN
from app.services.trophies.retro import RetroAchievements
from app.services.trophies.steam import Steam

SERVICES: dict[str, Service] = {s.name: s for s in (Steam(), PSN(), PS4(), RetroAchievements())}

REFRESH_LIST_AFTER = timedelta(days=30)  # trophy lists and percentages change slowly

running: dict[str, str] = {}  # connection id -> "12 of 80", while a sync runs
_tasks: set[asyncio.Task] = set()


def services_of(system: str) -> list[Service]:
    """Where a platform's trophies can come from (a PS4: PSN and the console itself)."""
    return [s for s in SERVICES.values() if system in s.systems]


def service_of(system: str) -> Optional[Service]:
    """The platform's own service: its trophy lists, ids and name."""
    return next((s for s in services_of(system) if s.sets == s.name), None)


def set_key(service: str, set_id: str) -> str:
    return f"{service}:{set_id}"


def account_of(conn: Connection) -> Account:
    secret = decrypt(conn.secret)
    if SERVICES[conn.service].needs_secret and not secret:
        raise LoginExpired("The saved login can't be read any more. Connect the account again.")

    async def save(new: dict) -> None:
        await _update(conn, secret=encrypt(new))

    return Account(conn.account_id, conn.account_name, secret or {}, save)


async def _update(conn: Connection, **fields) -> None:
    # never an upsert: a sync that is still running must not bring back a connection the user removed
    await _raw_collection(Connection).update_one({"_id": conn.id}, {"$set": fields})


async def refresh_titles(conn: Connection, account: Account) -> None:
    conn.titles = await SERVICES[conn.service].titles(account)
    conn.titles_at = utcnow()
    await _update(conn, titles=[t.model_dump() for t in conn.titles], titles_at=conn.titles_at)


# --- which set belongs to a game -------------------------------------------------------------------
def link_for(game: Game, system: str) -> Optional[TrophyLink]:
    return next((x for x in game.trophy_links if x.system == system), None)


async def save_link(game: Game, link: TrophyLink) -> None:
    game.trophy_links = [x for x in game.trophy_links if x.system != link.system and x.system in game.played_on] + [link]
    await _raw_collection(Game).update_one(
        {"_id": game.id}, {"$set": {"trophy_links": [x.model_dump() for x in game.trophy_links]}})


async def link_games(games: Iterable[Game], conn: Connection, account: Account) -> None:
    """Find the sets of games that don't have one yet. Existing links are never touched."""
    service = SERVICES[conn.service]
    todo = [(g, s) for g in games for s in g.played_on if s in service.systems and not link_for(g, s)]
    if not todo:
        return
    families, apps = {}, {}
    try:
        families = await families_of({g.igdb_id for g, _ in todo})
        if service.name == "steam":
            apps = await steam_apps_of({i for f in families.values() for i in f.ids})
    except Exception as e:  # IGDB only makes matching better; the game's own title still works
        print(f"🏆 matching without IGDB ({e.__class__.__name__})")

    for game, system in todo:
        family = families.get(game.igdb_id)
        members = [family.primary, *family.members] if family else []
        options = await service.options(account, system, conn.titles)
        match = None
        if service.name == "steam":
            ids = list(dict.fromkeys(app for m in members for app in apps.get(m["id"], [])))
            owned = [t for t in options if t.set_id in ids]
            if owned:
                match = max(owned, key=lambda t: t.activity)
            elif ids:  # not owned (family sharing): the game's main Steam page
                match = Title(set_id=ids[0], name=game.title, systems=["steam"])
        if not match:
            match = find([game.title, *(m["name"] for m in members)], options)
        if match:
            await save_link(game, TrophyLink(system=system, set_id=match.set_id, name=match.name))


# --- trophies of one game --------------------------------------------------------------------------
async def sync_set(conn: Connection, account: Account, link: TrophyLink, *, force: bool = False) -> bool:
    """Returns whether the service had to be asked."""
    service = SERVICES[conn.service]
    key = set_key(service.sets, link.set_id)
    title = next((t for t in conn.titles if t.set_id == link.set_id), None)
    activity = title.activity if title else 0
    title = title or Title(set_id=link.set_id, name=link.name, systems=[link.system])
    stored = await TrophySet.find_one(TrophySet.key == key)
    recent = bool(stored and not stored.partial and utcnow() - stored.fetched_at < REFRESH_LIST_AFTER)
    progress = await TrophyProgress.find_one({"owner_id": conn.owner_id, "key": key, "source": service.name})
    if (not force and recent and progress and progress.activity == activity
            and utcnow() - progress.synced_at < REFRESH_LIST_AFTER):
        return False

    got = await service.fetch(account, title, recent)
    if got.trophies is None and stored and set(got.rarity) - {t.id for t in stored.trophies}:
        got = await service.fetch(account, title, False)  # a DLC added trophies we don't know yet
    sets = _raw_collection(TrophySet)
    if got.trophies is not None and not (got.partial and stored and not stored.partial):  # never worse data
        await sets.update_one({"key": key}, {"$set": {
            "name": got.name, "trophies": [t.model_dump() for t in got.trophies], "fetched_at": utcnow(),
            "partial": got.partial}}, upsert=True)
    elif got.rarity and stored:
        for t in stored.trophies:
            t.rarity = got.rarity.get(t.id, t.rarity)
        await sets.update_one({"key": key}, {"$set": {"trophies": [t.model_dump() for t in stored.trophies]}})
    if await Connection.get(conn.id):  # not disconnected in the meantime
        await _raw_collection(TrophyProgress).update_one(
            {"owner_id": conn.owner_id, "key": key, "source": service.name},
            {"$set": {"earned": [e.model_dump() for e in got.earned], "activity": activity, "synced_at": utcnow()}},
            upsert=True)
    return True


async def sync_game(game: Game) -> None:
    """Right now, for every connected account this game needs."""
    wanted = defaultdict(list)
    for system in game.played_on:
        for service in services_of(system):
            wanted[service.name].append(system)
    errors = []
    for name, systems in wanted.items():
        conn = await Connection.find_one({"owner_id": game.owner_id, "service": name})
        if not conn:
            continue
        try:
            account = account_of(conn)
            if not conn.titles_at or utcnow() - conn.titles_at > timedelta(minutes=10):
                await refresh_titles(conn, account)
            await link_games([game], conn, account)
            for system in systems:
                link = link_for(game, system)
                if link and link.set_id:
                    await sync_set(conn, account, link, force=True)
        except Unreachable:  # a console that is off: what it said last time stays
            continue
        except ServiceError as e:  # the other services still get their turn
            if isinstance(e, LoginExpired):
                await _update(conn, error=str(e), needs_login=True)
            errors.append(str(e))
    if errors:
        raise HTTPException(502, " ".join(errors))


# --- a whole account -------------------------------------------------------------------------------
async def sync_connection(conn: Connection) -> None:
    cid = str(conn.id)
    if cid in running:
        return
    running[cid] = ""
    service = SERVICES[conn.service]
    try:
        await _update(conn, last_attempt_at=utcnow())
        account = account_of(conn)
        await refresh_titles(conn, account)
        games = await Game.find({"owner_id": conn.owner_id, "played_on": {"$in": service.systems}}).to_list()
        await link_games(games, conn, account)
        links = {x.set_id: x for g in games for x in g.trophy_links
                 if x.set_id and x.system in service.systems and x.system in g.played_on}
        failed = 0
        for i, link in enumerate(links.values()):
            running[cid] = f"{i + 1} of {len(links)}"
            if not await Connection.get(conn.id):
                return
            try:
                asked = await sync_set(conn, account, link)
                failed = 0
            except (LoginExpired, Unreachable):
                raise
            except ServiceError:
                asked = True
                failed += 1
                if failed >= 3:  # it isn't the game, it's the service
                    raise
            if asked:
                await asyncio.sleep(service.pause)
        await _update(conn, last_sync_at=utcnow(), error=None, needs_login=False, offline_since=None)
    except Unreachable:
        await _update(conn, offline_since=conn.offline_since or utcnow(), error=None)
    except ServiceError as e:
        await _update(conn, error=str(e), needs_login=isinstance(e, LoginExpired))
    except Exception as e:  # class name only: the message could contain a key
        print(f"🏆 {conn.service} sync failed: {e.__class__.__name__}")
        await _update(conn, error="Something went wrong while syncing. It will be tried again later.")
    finally:
        running.pop(cid, None)


def start_sync(conn: Connection) -> None:
    task = asyncio.create_task(sync_connection(conn))
    _tasks.add(task)  # asyncio itself only keeps a weak reference
    task.add_done_callback(_tasks.discard)


def _due(conn: Connection, service: Service) -> bool:
    now = utcnow()
    synced = not conn.last_sync_at or now - conn.last_sync_at > timedelta(seconds=service.sync_every)
    tried = not conn.last_attempt_at or now - conn.last_attempt_at > timedelta(seconds=service.retry_after)
    return synced and tried


async def trophy_sync_loop() -> None:
    await asyncio.sleep(60)
    while True:
        try:
            for conn in await Connection.find({"needs_login": False}).to_list():
                if conn.service in SERVICES and _due(conn, SERVICES[conn.service]):
                    await sync_connection(conn)
        except Exception as e:
            print(f"🏆 trophy sync loop error: {e.__class__.__name__}")
        await asyncio.sleep(600)
