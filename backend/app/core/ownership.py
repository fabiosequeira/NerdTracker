"""Per-user libraries.

Every library item (movie, show, anime, game, comic, manga, book, audiobook) has an `owner_id`.
Every query a route makes goes through these helpers, so an item that belongs to someone else
behaves exactly like one that doesn't exist (404), never like a "forbidden" one: other users'
libraries can't even be probed.
"""
from __future__ import annotations

from typing import Type, TypeVar

from beanie import Document, PydanticObjectId
from fastapi import HTTPException

from app.models.anime import Anime
from app.models.audiobook import Audiobook
from app.models.book import Book
from app.models.comic import Comic
from app.models.game import Game
from app.models.manga import Manga
from app.models.movie import Movie
from app.models.show import Show

D = TypeVar("D", bound=Document)

# collection name -> model, for everything that belongs to a user's library
LIBRARY_MODELS: dict[str, Type[Document]] = {
    "movies": Movie,
    "shows": Show,
    "anime": Anime,
    "games": Game,
    "comics": Comic,
    "manga": Manga,
    "books": Book,
    "audiobooks": Audiobook,
}

# the provider id that identifies "the same thing" within one library (books/audiobooks use claim keys)
PROVIDER_ID: dict[str, str] = {
    "movies": "tmdb_id",
    "shows": "tmdb_id",
    "anime": "tmdb_id",
    "games": "igdb_id",
    "comics": "comicvine_id",
    "manga": "anilist_id",
}


async def owned_or_404(model: Type[D], item_id: PydanticObjectId, owner_id: PydanticObjectId, label: str) -> D:
    doc = await model.find_one({"_id": item_id, "owner_id": owner_id})
    if not doc:
        raise HTTPException(status_code=404, detail=f"{label} not found")
    return doc


async def find_owned(model: Type[D], owner_id: PydanticObjectId, **fields) -> D | None:
    return await model.find_one({"owner_id": owner_id, **fields})
