"""The Trophies tab of a game."""
from __future__ import annotations

from typing import Optional

from beanie import PydanticObjectId
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict

from app.core.auth import current_user
from app.core.game_systems import SYSTEMS
from app.core.ownership import owned_or_404
from app.models.game import Game, TrophyLink
from app.models.trophies import Connection, TrophyProgress, TrophySet
from app.models.user import User
from app.services.trophies.base import ServiceError
from app.services.trophies.matching import similarity
from app.services.trophies.sync import SERVICES, account_of, link_for, save_link, service_of, services_of, set_key, sync_game

router = APIRouter(prefix="/games", tags=["trophies"])
LABELS = {s.key: s.label for s in SYSTEMS}


async def _section(game: Game, system: str) -> dict:
    service = service_of(system)
    out = {"system": system, "label": LABELS.get(system, system), "service": None, "service_label": None,
           "connected": False, "link": None, "owned": None, "synced_at": None, "trophies": []}
    if not service:
        return out
    link = link_for(game, system)
    conns = await _connections(game, system)
    conn = next((c for c in conns if c.service == service.name), None)
    # only the console connected (no PSN): name that instead
    label = service.label if conn or not conns else SERVICES[conns[0].service].label
    out |= {"service": service.name, "service_label": label, "connected": bool(conns),
            "link": link.model_dump() if link else None}
    if not link or not link.set_id:
        return out
    if service.name == "steam" and conn and conn.titles_at:
        # Steam shows what a player earned only in games their account has
        out["owned"] = any(t.set_id == link.set_id for t in conn.titles)
    key = set_key(service.name, link.set_id)
    trophy_set = await TrophySet.find_one(TrophySet.key == key)
    rows = await TrophyProgress.find({"owner_id": game.owner_id, "key": key}).to_list()
    if not trophy_set or not rows:
        return out
    earned: dict[str, dict] = {}
    for e in (e for row in rows for e in row.earned):
        have = earned.setdefault(e.id, {"at": None, "hardcore": False})
        have["hardcore"] |= e.hardcore
        if e.at and (not have["at"] or e.at < have["at"]):
            have["at"] = e.at
    trophies = []
    for t in trophy_set.trophies:
        mine = earned.get(t.id)
        trophies.append({**t.model_dump(), "earned": mine is not None, "hardcore": bool(mine and mine["hardcore"]),
                         "earned_at": mine["at"].isoformat() + "Z" if mine and mine["at"] else None})
    return out | {"synced_at": max(r.synced_at for r in rows).isoformat() + "Z", "trophies": trophies}


async def _payload(game: Game) -> list[dict]:
    return [await _section(game, s) for s in game.played_on]


async def _game(game_id: PydanticObjectId, user: User) -> Game:
    return await owned_or_404(Game, game_id, user.id, "Game")


@router.get("/{game_id}/trophies")
async def get_trophies(game_id: PydanticObjectId, user: User = Depends(current_user)):
    """What is stored, one section per platform the game was played on. Never asks a service."""
    return await _payload(await _game(game_id, user))


@router.post("/{game_id}/trophies/sync")
async def sync_trophies(game_id: PydanticObjectId, user: User = Depends(current_user)):
    game = await _game(game_id, user)
    await sync_game(game)
    return await _payload(game)


async def _connections(game: Game, system: str) -> list[Connection]:
    """The user's connected accounts that have this platform's trophies, the platform's own first."""
    names = [s.name for s in services_of(system)]
    found = await Connection.find({"owner_id": game.owner_id, "service": {"$in": names}}).to_list()
    return sorted(found, key=lambda c: names.index(c.service))


async def _options(game: Game, system: str):
    service = service_of(system)
    if not service or system not in game.played_on:
        raise HTTPException(422, "This game wasn't played on that platform.")
    conns = await _connections(game, system)
    if not conns:
        raise HTTPException(409, f"Connect your {service.label} account first.")
    conn = conns[0]
    try:
        return await SERVICES[conn.service].options(account_of(conn), system, conn.titles)
    except ServiceError as e:
        raise HTTPException(502, str(e))


@router.get("/{game_id}/trophies/options")
async def link_options(game_id: PydanticObjectId, system: str, q: str = Query("", max_length=200),
                       user: User = Depends(current_user)):
    """Games on the service that this one could be, most similar title first."""
    game = await _game(game_id, user)
    query = q.strip() or game.title
    best = sorted(await _options(game, system), key=lambda t: similarity(query, t.name), reverse=True)
    return [{"set_id": t.set_id, "name": t.name} for t in best[:20]]


class LinkChoice(BaseModel):
    model_config = ConfigDict(extra="forbid")
    system: str
    set_id: Optional[str]  # null = this game has no trophies there


@router.put("/{game_id}/trophies/link")
async def choose_link(game_id: PydanticObjectId, body: LinkChoice, user: User = Depends(current_user)):
    """The user's own choice; automatic matching leaves it alone from now on."""
    game = await _game(game_id, user)
    option = next((t for t in await _options(game, body.system) if t.set_id == body.set_id), None)
    if body.set_id and not option:
        raise HTTPException(422, "That game isn't in the list.")
    await save_link(game, TrophyLink(system=body.system, set_id=body.set_id, name=option.name if option else "", manual=True))
    if option:
        await sync_game(game)
    return await _payload(game)
