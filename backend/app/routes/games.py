from fastapi import APIRouter, HTTPException, Query, Body
from beanie import PydanticObjectId
from app.models.game import Game, Trophy
from typing import List, Optional
from app.core.http import get_client
from fastapi import Depends
from app.core.listing import list_documents
from app.core.auth import current_user
from app.models.user import User
from app.core.dates import from_unix
from app.core.game_systems import clean_systems, public_systems
from app.services.igdb import IGDB_CLIENT_ID, family_of, get_igdb_token
from pydantic import BaseModel, ConfigDict, Field
import time

router = APIRouter(prefix="/games", tags=["games"])

# Fields the grid doesn't need; omitted from the list by default (use ?full=true for everything).
LIST_EXCLUDE = (
    "screenshots", "artworks", "websites", "dlcs", "expansions", "remakes", "remasters",
    "bundles", "involved_companies", "summary", "storyline", "trophies",
    "trophy_links",
)


@router.get("/", response_model=list[Game])
async def list_games(full: bool = False, user: User = Depends(current_user)):
    return await list_documents(Game, LIST_EXCLUDE, full, owner_id=user.id)


@router.get("/systems")
async def list_systems():
    """Everything a game can have been played on, for the "where did you play it?" picker."""
    return public_systems()


@router.post("/", response_model=Game)
async def add_game(    
    igdb_id: int = Query(..., description="IGDB game ID"),
    played_on: list[str] = Query([], description="Where you played it: keys from GET /games/systems"),
    trophies: Optional[List[Trophy]] = Body(None, description="Optional list of trophies"),
    user: User = Depends(current_user)
):
    played_on = clean_systems(played_on)
    #check for existing game, under any of its IGDB entries (editions, ports, remasters)
    family = await family_of(igdb_id)
    existing = await Game.find_one({"owner_id": user.id, "igdb_id": {"$in": family.ids if family else [igdb_id]}})
    if existing:
        raise HTTPException(status_code=409, detail=f"“{existing.title}” is already in your library.")
    
    token = await get_igdb_token()
    url = "https://api.igdb.com/v4/games"
    headers = {
        "Client-ID": IGDB_CLIENT_ID,
        "Authorization": f"Bearer {token}",
    }

    body = f"""
fields id, name, first_release_date, hypes, genres.name, rating, cover.image_id, 
       platforms.name, game_modes.name, rating_count, aggregated_rating, aggregated_rating_count, 
       screenshots.image_id, artworks.image_id, websites.url, dlcs.name, expansions.name, 
       remakes.name, remasters.name, bundles.name, involved_companies.company.name,
       summary, storyline;
where id = {igdb_id};
"""

    client = get_client()
    resp = await client.post(url, content=body, headers=headers)
    if resp.status_code != 200:
        raise HTTPException(status_code=resp.status_code, detail="IGDB request failed")
    data = resp.json()
    if not data:
        raise HTTPException(status_code=404, detail="Game not found in IGDB")
    details = data[0]


    payload = {
        "igdb_id": details.get("id"),
        "title": details.get("name"),
        "year": time.gmtime(details["first_release_date"]).tm_year if details.get("first_release_date") else None,
        "release_date": from_unix(details.get("first_release_date")) or "",
        "genres": [g.get("name") for g in details.get("genres", []) if g.get("name")],
        "category": details.get("category", {}).get("name") if details.get("category") else None,
        "game_modes": [m.get("name") for m in details.get("game_modes", []) if m.get("name")],
        "rating": round(details.get("rating"), 1) if details.get("rating") is not None else None,
        "rating_count": details.get("rating_count"),
        "aggregated_rating": round(details.get("aggregated_rating"), 1) if details.get("aggregated_rating") is not None else None,
        "aggregated_rating_count": details.get("aggregated_rating_count"),
        "popularity": details.get("hypes"),
        "cover": f"https://images.igdb.com/igdb/image/upload/t_720p/{details['cover']['image_id']}.jpg" if details.get("cover") else None,
        "screenshots": [
            f"https://images.igdb.com/igdb/image/upload/t_1080p/{s['image_id']}.jpg"
            for s in details.get("screenshots", [])[:12]   
            if s.get("image_id")
        ],
        "artworks": [
            f"https://images.igdb.com/igdb/image/upload/t_1080p/{a['image_id']}.jpg"
            for a in details.get("artworks", [])[:12]      
            if a.get("image_id")
        ],
        "videos": [
            v.get("video_id")
            for v in details.get("videos", [])[:6]         
            if v.get("video_id")
        ],
        "websites": [w.get("url") for w in details.get("websites", []) if w.get("url")],
        "platforms": list(family.platforms.values()) if family else [p.get("name") for p in details.get("platforms", []) if p.get("name")],
        "dlcs": [d.get("name") for d in details.get("dlcs", []) if d.get("name")],
        "expansions": [e.get("name") for e in details.get("expansions", []) if e.get("name")],
        "remakes": [r.get("name") for r in details.get("remakes", []) if r.get("name")],
        "remasters": [r.get("name") for r in details.get("remasters", []) if r.get("name")],
        "bundles": [b.get("name") for b in details.get("bundles", []) if b.get("name")],
        "involved_companies": [c.get("company", {}).get("name") for c in details.get("involved_companies", []) if c.get("company")],
        "collection": details.get("collection", {}).get("name") if details.get("collection") else None,
        "franchise": details.get("franchise", {}).get("name") if details.get("franchise") else None,
        "version_title": details.get("version_title"),
        "parent_game": details.get("parent_game", {}).get("name") if details.get("parent_game") else None,
        "language_supports": [l.get("language", {}).get("name") for l in details.get("language_supports", []) if l.get("language")],
        "summary": details.get("summary"),
        "storyline": details.get("storyline"),
    }

    game = Game(**payload, owner_id=user.id, played_on=played_on)
    await game.insert()
    return game



@router.delete("/{game_id}")
async def delete_game(game_id: PydanticObjectId, user: User = Depends(current_user)):
    game = await Game.find_one({"_id": game_id, "owner_id": user.id})
    if not game:
        raise HTTPException(status_code=404, detail="Game not found")
    await game.delete()
    return {"message": f"Game {game.title} deleted ✅"}



class GameUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    played_on: list[str] = Field(min_length=1)


@router.patch("/{game_id}", response_model=Game)
async def update_game(game_id: PydanticObjectId, body: GameUpdate, user: User = Depends(current_user)):
    """Change where you played it."""
    played_on = clean_systems(body.played_on)
    game = await Game.find_one({"_id": game_id, "owner_id": user.id})
    if not game:
        raise HTTPException(status_code=404, detail="Game not found")
    await game.set({"played_on": played_on})
    return game


@router.get("/{game_id}", response_model=Game)
async def get_game(game_id: PydanticObjectId, user: User = Depends(current_user)):
    game = await Game.find_one({"_id": game_id, "owner_id": user.id})
    if not game:
        raise HTTPException(status_code=404, detail="Game not found")
    return game


