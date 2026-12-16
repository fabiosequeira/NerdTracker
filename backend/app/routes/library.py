"""Export / import of YOUR library (every user can do this; it never touches anyone else's data).

GET  /library/export   -> every item you own, every field, as one JSON file
POST /library/import   -> the file as the request body
       ?mode=merge    (default) items you already have are updated from the file, the rest added
       ?mode=replace  your library is emptied first, then filled from the file

File format (MongoDB Extended JSON):
    {
      "format": "nerdtracker-library", "version": 1,
      "exported_at": "...", "username": "fabioadmin",
      "counts": {"movies": 312, ...},
      "items":  {"movies": [ {...}, ... ], "shows": [...], ...}
    }

Safety rules on import:
  * every imported item is owned by the importing user, whatever the file says;
  * an item keeps its id only if that id is free or already one of your own items, so you can
    restore your own backup (same links as before) but a file can never overwrite someone else's item;
  * "the same item" = same _id, else the same TMDb / IGDB / ComicVine / AniList id, else (books and
    audiobooks) the same ISBN / ASIN / provider edition, exactly like adding by hand;
  * the whole file is validated before anything is written.
"""
from __future__ import annotations

from datetime import datetime, timezone

from bson import ObjectId, json_util
from bson.json_util import JSONMode, JSONOptions
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from pydantic import ValidationError

from app.core.auth import current_user
from app.core.listing import _raw_collection
from app.core.ownership import LIBRARY_MODELS, PROVIDER_ID
from app.models.user import User
from app.services.claims import claim_keys
from app.models.catalog import utcnow

router = APIRouter(prefix="/library", tags=["library"])

FORMAT = "nerdtracker-library"
VERSION = 1
_JSON = JSONOptions(json_mode=JSONMode.RELAXED, tz_aware=True)
MAX_BYTES = 200 * 1024 * 1024


def _catalog_service(name: str):
    if name == "books":
        from app.routes.books import service
    else:
        from app.routes.audiobooks import service
    return service


async def read_body(request: Request, limit: int = MAX_BYTES) -> bytes:
    chunks, size = [], 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > limit:
            raise HTTPException(413, "That file is too large.")
        chunks.append(chunk)
    return b"".join(chunks)


@router.get("/export")
async def export_library(user: User = Depends(current_user)):
    items, counts = {}, {}
    for name, model in LIBRARY_MODELS.items():
        docs = await _raw_collection(model).find({"owner_id": user.id}, {"owner_id": 0}).sort("_id", 1).to_list(length=None)
        items[name] = docs
        counts[name] = len(docs)
    now = datetime.now(timezone.utc)
    body = json_util.dumps(
        {"format": FORMAT, "version": VERSION, "exported_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
         "username": user.username, "counts": counts, "items": items},
        json_options=_JSON, ensure_ascii=False,
    )
    filename = f"nerdtracker-{user.username}-library-{now.strftime('%Y-%m-%d-%H%M')}.json"
    return Response(body.encode("utf-8"), media_type="application/json",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"', "Cache-Control": "no-store"})


def _parse(raw: bytes) -> dict[str, list]:
    try:
        data = json_util.loads(raw.decode("utf-8-sig"), json_options=_JSON)
    except Exception as e:
        raise HTTPException(400, f"Not a valid JSON file ({e.__class__.__name__}).")
    if isinstance(data, dict) and data.get("format") == "nerdtracker-backup":
        raise HTTPException(400, "That's a full database backup. An admin restores those under “Entire database”.")
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise HTTPException(400, "This isn't a NerdTracker library file.")
    if not isinstance(data.get("version"), int) or data["version"] > VERSION:
        raise HTTPException(400, f"Library file version {data.get('version')!r} is newer than this app understands.")
    items = data.get("items")
    if not isinstance(items, dict):
        raise HTTPException(400, "The file has no items in it.")
    unknown = set(items) - set(LIBRARY_MODELS)
    if unknown:
        raise HTTPException(400, f"Unknown section(s) in the file: {', '.join(sorted(unknown))}")
    return items


def _validate(items: dict[str, list]) -> list[tuple[str, object, object]]:
    """-> [(collection, incoming _id or None, validated model)], or 400 naming the first bad item."""
    out = []
    for name, docs in items.items():
        if not isinstance(docs, list):
            raise HTTPException(400, f"“{name}” must be a list.")
        model = LIBRARY_MODELS[name]
        for i, raw in enumerate(docs):
            if not isinstance(raw, dict):
                raise HTTPException(400, f"{name} #{i + 1} is not an object.")
            raw = dict(raw)
            incoming_id = raw.pop("_id", None)
            raw.pop("id", None)
            raw.pop("owner_id", None)  # never trust the file about ownership
            try:
                doc = model.model_validate(raw)
            except ValidationError as e:
                title = raw.get("title") or f"#{i + 1}"
                raise HTTPException(400, f"{name}: “{title}” is invalid ({e.errors()[0].get('msg', 'bad data')}).")
            out.append((name, incoming_id if isinstance(incoming_id, ObjectId) else None, doc))
    return out


@router.post("/import")
async def import_library(request: Request, mode: str = Query("merge", pattern="^(merge|replace)$"),
                         user: User = Depends(current_user)):
    rows = _validate(_parse(await read_body(request)))  # nothing is written before this passes

    if mode == "replace":
        from app.services.users import delete_library

        await delete_library(user.id)

    result = {name: {"added": 0, "updated": 0} for name in LIBRARY_MODELS}
    for name, incoming_id, doc in rows:
        model = LIBRARY_MODELS[name]
        coll = _raw_collection(model)
        catalog = _catalog_service(name) if name in ("books", "audiobooks") else None

        # 1. is it already in this user's library?
        match = None
        if incoming_id is not None:
            match = await coll.find_one({"_id": incoming_id, "owner_id": user.id}, {"_id": 1})
        pid = PROVIDER_ID.get(name)
        if match is None and pid and getattr(doc, pid, None) is not None:
            match = await coll.find_one({"owner_id": user.id, pid: getattr(doc, pid)}, {"_id": 1})
        if match is None and catalog is not None:
            for key in catalog._keys_for(doc, user.id):
                row = await catalog.claims.get(key)
                if row and await coll.find_one({"_id": ObjectId(row.doc_id), "owner_id": user.id}, {"_id": 1}):
                    match = {"_id": ObjectId(row.doc_id)}
                    break

        # 2. which id to store it under
        if match is not None:
            target_id = match["_id"]
        elif incoming_id is not None and not await coll.find_one({"_id": incoming_id}, {"_id": 1}):
            target_id = incoming_id  # free: keep it, so links from before still work
        else:
            target_id = ObjectId()  # new, or the id belongs to someone else

        doc.id = target_id
        doc.owner_id = user.id
        if catalog is not None and match is not None:
            doc.updated_at = utcnow()
        await doc.save()  # insert, or replace the matched item
        result[name]["updated" if match is not None else "added"] += 1

        if catalog is not None:
            # identity keys, exactly as when adding by hand (refresh their set if the item changed)
            await catalog.claims.delete_for_doc(str(target_id))
            await claim_keys(catalog.claims, catalog._keys_for(doc, user.id), str(target_id),
                             doc_exists=catalog._exists, now=utcnow, tolerate_conflicts=True)

    return {"mode": mode, "items": {k: v for k, v in result.items() if v["added"] or v["updated"]}}
