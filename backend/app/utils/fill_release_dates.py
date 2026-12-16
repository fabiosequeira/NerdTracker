"""One-off backfill: give every existing item a full ``release_date``.

Items added before the field existed only have ``year``. On startup this looks up the real date
for anything still missing it (each source asked politely, in batches where the API allows),
then writes just that one field. After the first successful run it finds nothing to do.

* lookup worked and the source has a date      -> that date
* lookup worked but the source has no date     -> the year as 'YYYY' (or '' if no year either)
* lookup failed (network, rate limit, API down)-> left alone, retried on the next start
"""
import asyncio

from app.core.dates import clean_iso, from_parts, from_unix
from app.core.http import get_client
from app.core.listing import _raw_collection
from app.models.anime import Anime
from app.models.comic import Comic
from app.models.game import Game
from app.models.manga import Manga
from app.models.movie import Movie
from app.models.show import Show

MISSING = {"$or": [{"release_date": {"$exists": False}}, {"release_date": None}]}


async def _missing(model, id_field: str):
    return await _raw_collection(model).find(MISSING, {"_id": 1, "year": 1, "title": 1, id_field: 1}).to_list(length=None)


async def _store(model, doc: dict, found: str | None):
    """found: a date, '' (source has none) or None (lookup failed -> skip)."""
    if found is None:
        return False
    value = found or (str(doc["year"]) if doc.get("year") else "")
    await _raw_collection(model).update_one({"_id": doc["_id"]}, {"$set": {"release_date": value}})
    return True


async def _fill_tmdb(model, kind: str, date_key: str):
    from app.routes.tmdb import TMDB_API_KEY, TMDB_BASE

    docs = await _missing(model, "tmdb_id")
    if not docs:
        return
    client = get_client()
    sem = asyncio.Semaphore(4)

    async def one(doc):
        if not doc.get("tmdb_id"):
            return await _store(model, doc, "")
        async with sem:
            try:
                r = await client.get(f"{TMDB_BASE}/{kind}/{doc['tmdb_id']}", params={"api_key": TMDB_API_KEY})
            except Exception:
                return False
        if r.status_code == 404:
            return await _store(model, doc, "")
        if r.status_code != 200:
            return False
        return await _store(model, doc, clean_iso(r.json().get(date_key)) or "")

    done = sum(await asyncio.gather(*(one(d) for d in docs)))
    print(f"📅 {model.__name__}: release dates filled for {done}/{len(docs)}")


async def _fill_games():
    from app.services.igdb import IGDB_CLIENT_ID, get_igdb_token

    docs = await _missing(Game, "igdb_id")
    if not docs:
        return
    done = 0
    try:
        token = await get_igdb_token()
    except Exception as e:
        print(f"📅 Game: release date backfill skipped ({e})")
        return
    headers = {"Client-ID": IGDB_CLIENT_ID, "Authorization": f"Bearer {token}"}
    for i in range(0, len(docs), 400):  # IGDB returns at most 500 per query
        batch = docs[i : i + 400]
        ids = ",".join(str(d["igdb_id"]) for d in batch if d.get("igdb_id"))
        if not ids:
            continue
        try:
            r = await get_client().post(
                "https://api.igdb.com/v4/games",
                content=f"fields id, first_release_date; where id = ({ids}); limit 500;",
                headers=headers,
            )
            r.raise_for_status()
        except Exception as e:
            print(f"📅 Game: IGDB lookup failed ({e})")
            continue
        found = {g["id"]: from_unix(g.get("first_release_date")) or "" for g in r.json()}
        for d in batch:
            done += await _store(Game, d, found.get(d.get("igdb_id"), ""))
        await asyncio.sleep(0.3)  # IGDB: 4 requests / second
    print(f"📅 Game: release dates filled for {done}/{len(docs)}")


async def _fill_manga():
    docs = await _missing(Manga, "anilist_id")
    if not docs:
        return
    query = """
    query ($ids: [Int]) {
      Page(perPage: 50) { media(id_in: $ids, type: MANGA) { id startDate { year month day } } }
    }"""
    done = 0
    for i in range(0, len(docs), 50):
        batch = docs[i : i + 50]
        ids = [d["anilist_id"] for d in batch if d.get("anilist_id")]
        if not ids:
            continue
        try:
            r = await get_client().post("https://graphql.anilist.co", json={"query": query, "variables": {"ids": ids}})
            r.raise_for_status()
            media = r.json()["data"]["Page"]["media"]
        except Exception as e:
            print(f"📅 Manga: AniList lookup failed ({e})")
            continue
        found = {m["id"]: from_parts(**{k: (m.get("startDate") or {}).get(k) for k in ("year", "month", "day")}) or "" for m in media}
        for d in batch:
            done += await _store(Manga, d, found.get(d.get("anilist_id"), ""))
        await asyncio.sleep(1)  # AniList: 90 requests / minute
    print(f"📅 Manga: release dates filled for {done}/{len(docs)}")


async def _fill_comics():
    from app.routes.comics import COMICVINE_API_KEY, COMICVINE_HEADERS, first_issue_date

    docs = await _missing(Comic, "comicvine_id")
    done = 0
    for d in docs:
        if not d.get("comicvine_id"):
            done += await _store(Comic, d, "")
            continue
        try:
            r = await get_client().get(
                f"https://comicvine.gamespot.com/api/volume/4050-{d['comicvine_id']}/",
                params={"api_key": COMICVINE_API_KEY, "format": "json", "field_list": "first_issue"},
                headers=COMICVINE_HEADERS,
            )
            found = await first_issue_date(r.json().get("results") or {}) if r.status_code == 200 else None
        except Exception:
            found = None
        done += await _store(Comic, d, found)
        await asyncio.sleep(2)  # ComicVine asks for about one request per second (this makes two)
    if docs:
        print(f"📅 Comic: release dates filled for {done}/{len(docs)}")


async def fill_release_dates():
    # one source at a time is plenty: this only does real work once
    for job in (
        lambda: _fill_tmdb(Movie, "movie", "release_date"),
        lambda: _fill_tmdb(Show, "tv", "first_air_date"),
        lambda: _fill_tmdb(Anime, "tv", "first_air_date"),
        _fill_games,
        _fill_manga,
        _fill_comics,
    ):
        try:
            await job()
        except Exception as e:  # never take the API down over a backfill
            print(f"📅 release date backfill error: {e}")
