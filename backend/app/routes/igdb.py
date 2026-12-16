from fastapi import APIRouter, HTTPException, Query

from app.core.cache import TTLCache
from app.core.dates import from_unix
from app.core.game_systems import suggest
from app.services.igdb import Family, family_of, search_families

router = APIRouter(prefix="/igdb", tags=["igdb"])

MAX_RESULTS = 12
_search_cache = TTLCache(ttl=300, maxsize=256)


def _result(family: Family) -> dict:
    g = family.primary
    released = from_unix(g.get("first_release_date"))
    return {
        "id": g["id"],
        "ids": family.ids,  # every entry found for this game, to recognise one that's already in the library
        "systems": suggest(family.platforms),  # what those entries came out on, for the picker
        "title": g.get("name"),
        "year": int(released[:4]) if released else None,
        "popularity": max(m.get("hypes") or 0 for m in family.members),
        "genres": [genre["name"] for genre in g.get("genres") or []],
        "rating": round(g["rating"], 1) if g.get("rating") else None,
        "poster": f"https://images.igdb.com/igdb/image/upload/t_cover_big/{g['cover']['image_id']}.jpg"
                  if g.get("cover") else None,
    }


async def _search_games(query: str):
    return [_result(f) for f in (await search_families(query))[:MAX_RESULTS]]


@router.get("/search/game")
async def search_games(query: str = Query(..., min_length=2, max_length=200)):
    """One result per game: its editions, ports and remasters are folded into it."""
    return await _search_cache.get_or_load((query.strip().casefold(),), lambda: _search_games(query))


@router.get("/game/{igdb_id}/systems")
async def game_systems(igdb_id: int) -> list[str]:
    """Keys of the systems any version of this game came out on (see GET /games/systems)."""
    family = await family_of(igdb_id)
    if not family:
        raise HTTPException(404, "Game not found in IGDB")
    return suggest(family.platforms)
