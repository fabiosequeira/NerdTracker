from fastapi import APIRouter, HTTPException
from beanie import PydanticObjectId
from app.models.manga import Manga
from app.core.cache import TTLCache
from app.core.http import get_client
from fastapi import Depends
from app.core.listing import list_documents
from app.core.auth import current_user
from app.models.user import User
from app.core.dates import from_parts
import re
from html import unescape
import httpx
import os
from dotenv import load_dotenv
load_dotenv()

router = APIRouter(prefix="/manga", tags=["manga"])

def clean_description(html: str):
    if not html:
        return None

    text = re.sub(r'<br\s*/?>', '\n', html)
    text = re.sub(r'<[^>]+>', '', text)
    return unescape(text).strip()


_search_cache = TTLCache(ttl=300, maxsize=256)


async def _search_manga_upstream(query: str):
    url = "https://graphql.anilist.co/"
    graphql_query = """
    query ($search: String) {
      Page(perPage: 10) {
        media(search: $search, type: MANGA) {
          id
          title {
            romaji
            english
          }
          startDate {
            year
          }
          coverImage {
            extraLarge
          }
        }
      }
    }
    """
    variables = {"search": query}

    # Errors propagate (so a failed lookup is never cached); the route turns them into [].
    resp = await get_client().post(url, json={"query": graphql_query, "variables": variables})
    resp.raise_for_status()
    data = resp.json()

    media_list = data.get("data", {}).get("Page", {}).get("media", [])
    results = []
    for item in media_list:
        results.append({
            "id": item["id"],
            "title": item["title"].get("english") or item["title"].get("romaji") or "Unknown",
            "year": item.get("startDate", {}).get("year"),
            "poster": item.get("coverImage", {}).get("extraLarge"),
        })

    return results


@router.get("/search")
async def search_manga(query: str):
    try:
        return await _search_cache.get_or_load(query.strip().casefold(), lambda: _search_manga_upstream(query))
    except httpx.HTTPStatusError as e:
        print(f"AniList error: {e.response.status_code} {e.response.text}")
        return []
    except Exception as e:
        print(f"AniList request failed: {e}")
        return []

# Fields the grid doesn't need; omitted from the list by default (use ?full=true for everything).
LIST_EXCLUDE = ("summary", "banner_image", "trailer_site", "trailer_id", "trailer_thumbnail")

@router.get("/", response_model=list[Manga])
async def list_manga(full: bool = False, user: User = Depends(current_user)):
    return await list_documents(Manga, LIST_EXCLUDE, full, owner_id=user.id)

@router.post("/", response_model=Manga)
async def add_manga(anilist_id: int, user: User = Depends(current_user)):

    # check for existing
    existing = await Manga.find_one({"owner_id": user.id, "anilist_id": anilist_id})
    if existing:
        raise HTTPException(status_code=400, detail="Manga already exists")

    url = "https://graphql.anilist.co"

    graphql_query = """
    query ($id: Int) {
      Media(id: $id, type: MANGA) {
        id
        title {
          romaji
          english
          native
        }
        bannerImage
        averageScore
        countryOfOrigin
        coverImage {
          extraLarge
        }
        description
        genres
        isAdult
        startDate {
          year
          month
          day
        }
        status
        trailer {
          site
          id
          thumbnail
        }
        popularity
      }
    }
    """

    variables = {"id": anilist_id}

    resp = await get_client().post(url, json={
        "query": graphql_query,
        "variables": variables
    })

    if resp.status_code != 200:
        raise HTTPException(status_code=resp.status_code, detail="AniList request failed")

    data = resp.json()

    media = data.get("data", {}).get("Media")
    if not media:
        raise HTTPException(status_code=404, detail="Manga not found")

    payload = {
        "anilist_id": media["id"],
        "title": media["title"]["english"] or media["title"]["romaji"],
        "title_native": media["title"].get("native"),
        "title_romaji": media["title"].get("romaji"),
        "year": media.get("startDate", {}).get("year"),
        "release_date": from_parts(**{k: (media.get("startDate") or {}).get(k) for k in ("year", "month", "day")}) or "",
        "poster": media.get("coverImage", {}).get("extraLarge"),
        "banner_image": media.get("bannerImage"),
        "genres": media.get("genres", []),
        "summary": clean_description(media.get("description")) or "No description available",
        "trailer_site": media.get("trailer", {}).get("site") or None,
        "trailer_id": media.get("trailer", {}).get("id") or None,
        "trailer_thumbnail": media.get("trailer", {}).get("thumbnail") or None,
        "average_score": media.get("averageScore"),
        "popularity": media.get("popularity"),
        "country_of_origin": media.get("countryOfOrigin"),
    }

    manga = Manga(**payload, owner_id=user.id)
    await manga.insert()
    return manga


@router.delete("/{manga_id}")
async def delete_manga(manga_id: PydanticObjectId, user: User = Depends(current_user)):
    manga = await Manga.find_one({"_id": manga_id, "owner_id": user.id})
    if not manga:
        raise HTTPException(status_code=404, detail="Manga not found")
    await manga.delete()
    return {"message": f"Manga {manga.title} deleted ✅"}

@router.get("/{manga_id}", response_model=Manga)
async def get_manga(manga_id: PydanticObjectId, user: User = Depends(current_user)):
    manga = await Manga.find_one({"_id": manga_id, "owner_id": user.id})
    if not manga:
        raise HTTPException(status_code=404, detail="Manga not found")
    return manga