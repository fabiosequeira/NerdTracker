"""Backup & restore: the whole database as one JSON file.

Admins only. (Each user can export / import their own library: see routes/library.py.)

GET  /backup/export   -> every collection in the NerdTracker database, every document, every
                         field: all users (with their password hashes, so accounts come back as
                         they were), profile pictures, every library, the books' internal catalog
                         keys, plus each collection's index definitions. Login sessions and
                         connected game accounts are left out.
POST /backup/import   -> restore such a file (the raw JSON file as the request body).
       ?mode=replace  (default) each collection in the file is emptied, then refilled from the file
       ?mode=merge    documents are upserted by _id; anything not in the file is kept

File format (MongoDB Extended JSON, so ObjectIds and dates come back as the same types):

    {
      "format": "nerdtracker-backup",
      "version": 1,
      "exported_at": "2026-12-16T15:00:00Z",
      "database": "NerdTracker",
      "counts":      {"movies": 312, ...},        # informational
      "collections": {"movies": [ {...}, ... ], ...},
      "indexes":     {"movies": [ {"key": {"tmdb_id": 1}, "name": "tmdb_id_1"} ], ...}
    }

It is plain JSON: you can open it, diff it, or restore it straight into Mongo with
mongoimport / a script if this app is ever gone.
"""
from datetime import datetime, timezone
import re

from bson import json_util
from bson.json_util import JSONOptions, JSONMode
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from pymongo import ReplaceOne

from app.core.auth import admin_user
from app.core.listing import _raw_collection
from app.models.movie import Movie
from app.models.user import User
from app.routes.library import read_body

router = APIRouter(prefix="/backup", tags=["backup"])

FORMAT = "nerdtracker-backup"
VERSION = 1
_JSON = JSONOptions(json_mode=JSONMode.RELAXED, tz_aware=True)
_VALID_NAME = re.compile(r"^[A-Za-z0-9_.-]{1,100}$")
_BATCH = 500
SKIP = {"sessions", "connections"}  # logins, here and on Steam / PSN / ..., are never exported or restored


def _database():
    # any Beanie model knows the database it was initialised with
    return _raw_collection(Movie).database


async def _user_collections(db) -> list[str]:
    return sorted(n for n in await db.list_collection_names() if not n.startswith("system.") and n not in SKIP)


@router.get("/export")
async def export_backup(_: User = Depends(admin_user)):
    db = _database()
    collections, indexes, counts = {}, {}, {}
    for name in await _user_collections(db):
        coll = db[name]
        docs = await coll.find({}).sort("_id", 1).to_list(length=None)
        collections[name] = docs
        counts[name] = len(docs)
        indexes[name] = await _index_specs(coll)

    now = datetime.now(timezone.utc)
    body = json_util.dumps(
        {
            "format": FORMAT,
            "version": VERSION,
            "exported_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "database": db.name,
            "counts": counts,
            "collections": collections,
            "indexes": indexes,
        },
        json_options=_JSON,
        ensure_ascii=False,
    )
    filename = f"nerdtracker-backup-{now.strftime('%Y-%m-%d-%H%M')}.json"
    return Response(
        content=body.encode("utf-8"),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="{filename}"', "Cache-Control": "no-store"},
    )


async def _index_specs(coll) -> list[dict]:
    info = await coll.index_information()
    specs = []
    for name, spec in info.items():
        if name == "_id_":
            continue
        key = {field: direction for field, direction in spec["key"]}
        extra = {k: v for k, v in spec.items() if k not in ("key", "v", "ns")}
        specs.append({"name": name, "key": key, **extra})
    return specs


def _parse(raw: bytes) -> dict:
    try:
        data = json_util.loads(raw.decode("utf-8-sig"), json_options=_JSON)
    except Exception as e:
        raise HTTPException(400, f"Not a valid JSON file ({e.__class__.__name__}).")
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise HTTPException(400, "This isn't a NerdTracker backup file.")
    if not isinstance(data.get("version"), int) or data["version"] > VERSION:
        raise HTTPException(400, f"Backup version {data.get('version')!r} is newer than this app understands.")

    collections = data.get("collections")
    if not isinstance(collections, dict) or not collections:
        raise HTTPException(400, "The backup has no collections in it.")
    for name, docs in collections.items():
        if not _VALID_NAME.match(name) or name.startswith("system."):
            raise HTTPException(400, f"Invalid collection name in backup: {name!r}")
        if not isinstance(docs, list) or not all(isinstance(d, dict) and "_id" in d for d in docs):
            raise HTTPException(400, f"Collection {name!r} is malformed (every document needs an _id).")
        ids = [d["_id"] for d in docs]
        if len(set(map(str, ids))) != len(ids):
            raise HTTPException(400, f"Collection {name!r} has duplicate _id values.")
    if "users" in collections and not any(u.get("is_admin") for u in collections["users"]):
        raise HTTPException(400, "The backup's user list has no admin: restoring it would lock everyone out.")
    return data


@router.post("/import")
async def import_backup(request: Request, mode: str = Query("replace", pattern="^(replace|merge)$"),
                        me: User = Depends(admin_user)):
    # Everything is parsed and validated before the database is touched.
    data = _parse(await read_body(request))
    db = _database()
    result = {}

    for name, docs in data["collections"].items():
        if name in SKIP:
            continue
        coll = db[name]
        if mode == "replace":
            # delete_many (not drop) keeps the collection's indexes
            deleted = (await coll.delete_many({})).deleted_count
            for i in range(0, len(docs), _BATCH):
                await coll.insert_many(docs[i : i + _BATCH], ordered=False)
            result[name] = {"removed": deleted, "restored": len(docs)}
        else:
            upserted = modified = 0
            for i in range(0, len(docs), _BATCH):
                ops = [ReplaceOne({"_id": d["_id"]}, d, upsert=True) for d in docs[i : i + _BATCH]]
                r = await coll.bulk_write(ops, ordered=False)
                upserted += r.upserted_count
                modified += r.modified_count
            result[name] = {"added": upserted, "updated": modified, "total_in_file": len(docs)}

        # recreate any index the file lists that the collection doesn't have (e.g. fresh database)
        existing = await coll.index_information()
        for spec in (data.get("indexes") or {}).get(name, []):
            if not isinstance(spec, dict) or spec.get("name") in existing or not isinstance(spec.get("key"), dict):
                continue
            opts = {k: v for k, v in spec.items() if k in ("name", "unique", "sparse", "expireAfterSeconds", "partialFilterExpression")}
            try:
                await coll.create_index(list(spec["key"].items()), **opts)
            except Exception as e:  # an index problem must not undo a restore that already happened
                print(f"backup import: couldn't recreate index {spec.get('name')} on {name}: {e}")

    # A backup from before users existed has items without an owner: they go to the owner admin
    # (or you, if the restored user list has no owner).
    from app.services.users import adopt_unowned_data, library_owner

    owner = await library_owner()
    await adopt_unowned_data(owner.id if owner else me.id)

    # If the restore replaced the user list and your account isn't in it, you have to log in again.
    still_me = await User.get(me.id)
    return {"mode": mode, "exported_at": data.get("exported_at"), "collections": result,
            "relogin": still_me is None}
