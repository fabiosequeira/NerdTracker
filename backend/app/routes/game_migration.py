"""TEMP(game-migration): asks "where did you play it?" for games added before that question existed,
and merges the copies of one game that were added as separate IGDB entries.

Only used by the frontend page /game-migration. Once every user has done it, delete this file, that
page, and every line marked TEMP(game-migration).
"""
from beanie import PydanticObjectId
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app.core.auth import current_user
from app.core.game_systems import clean_systems, suggest
from app.models.game import Game
from app.models.user import User
from app.services.igdb import families_of

router = APIRouter(prefix="/game-migration", tags=["game-migration"])


@router.get("/")
async def pending(user: User = Depends(current_user)):
    """One row per game still to do. `games[0]` is the copy that stays if its copies are merged."""
    games = await Game.find({"owner_id": user.id}).sort("_id").to_list()
    if all(g.played_on for g in games):
        return []
    families = await families_of(g.igdb_id for g in games)

    groups: dict[int, list[Game]] = {}
    for g in games:
        family = families.get(g.igdb_id)
        groups.setdefault(family.root["id"] if family else g.igdb_id, []).append(g)

    rows = []
    for copies in groups.values():
        if all(g.played_on for g in copies):
            continue
        family = families.get(copies[0].igdb_id)
        primary = family.primary["id"] if family else None
        copies.sort(key=lambda g: (-len(g.trophies), g.igdb_id != primary))
        rows.append({
            "games": [{"id": str(g.id), "title": g.title, "year": g.year, "cover": g.cover, "platforms": g.platforms,
                       "played_on": g.played_on} for g in copies],
            "suggested": suggest(family.platforms) if family else [],
        })
    return sorted(rows, key=lambda r: (len(r["games"]) == 1, r["games"][0]["title"].casefold()))


class Answer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    keep: PydanticObjectId
    remove: list[PydanticObjectId] = []  # other copies of the same game, merged into `keep`
    played_on: list[str] = Field(min_length=1)


@router.post("/")
async def save(answers: list[Answer], user: User = Depends(current_user)):
    ids = [i for a in answers for i in (a.keep, *a.remove)]
    if len(set(ids)) != len(ids):
        raise HTTPException(422, "The same game is listed twice.")
    cleaned = [clean_systems(a.played_on) for a in answers]
    games = {g.id: g for g in await Game.find({"_id": {"$in": ids}, "owner_id": user.id}).to_list()}
    if len(games) != len(ids):
        raise HTTPException(404, "Some of these games are no longer in your library. Reload the page.")
    for answer, played_on in zip(answers, cleaned):  # nothing is written before everything above passed
        await games[answer.keep].set({"played_on": played_on})
        for copy in answer.remove:
            await games[copy].delete()
    return {"saved": len(answers), "merged": sum(len(a.remove) for a in answers)}
