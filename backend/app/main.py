from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
import asyncio
from app.routes import (
    movies, shows, animes, games, comics, mangas, tmdb, igdb, books, audiobooks, backup,
    auth, users, library, connections, game_trophies,
    game_migration,  # TEMP(game-migration)
)
from app.services.catalog import CatalogError
from app.services.users import adopt_unowned_data, ensure_owner_account
from app.core.auth import current_user
from app.db import init_db
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from app.core.http import close_client
from app.core.tasks import weekly_tmdb_sync
from app.services.trophies.sync import trophy_sync_loop
from app.utils.fill_anime import fill_animes
from app.utils.fill_shows import fill_shows
from app.utils.fill_release_dates import fill_release_dates
from app.utils.epic_to_steam import epic_to_steam

origins = ["*"]

app = FastAPI(title="NerdTracker API")

# Public: logging in, and profile pictures (an <img> can't send a login token).
app.include_router(auth.router)
app.include_router(users.public_router)

# Everything else needs a logged-in user. Each endpoint also takes the user itself and only ever
# reads / writes that user's items (app/core/ownership.py); this router-level check is a second
# lock on the same door, so a route that forgot its own can't leak anything.
LOGGED_IN = [Depends(current_user)]
for module in (tmdb, igdb, movies, shows, animes, games, comics, mangas, books, audiobooks, library, users, backup,
               connections, game_trophies,
               game_migration):  # TEMP(game-migration)
    app.include_router(module.router, dependencies=LOGGED_IN)

# JSON lists compress ~5-10x. Added before CORS so CORS stays the outermost middleware.
app.add_middleware(GZipMiddleware, minimum_size=500)
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=False,  # auth is a Bearer token, not a cookie
    allow_methods=["*"],
    allow_headers=["*"],
    max_age=86400,  # let browsers cache the CORS preflight instead of re-sending it constantly
)
@app.exception_handler(CatalogError)
async def catalog_error_handler(_: Request, exc: CatalogError):
    # keep the usual {"detail": "..."} shape; extras (existing_id, providers...) sit next to it
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail, **exc.extra})


@app.on_event("startup")
async def on_startup():
    await init_db()
    # first start with users: creates your admin account from .env; then (every start, no-op once
    # done) anything without an owner, i.e. the library from before users existed, becomes yours
    owner = await ensure_owner_account()
    await adopt_unowned_data(owner.id)
    await epic_to_steam()
    # Start the weekly TMDB sync as a background task
    asyncio.create_task(weekly_tmdb_sync())
    
    asyncio.create_task(fill_animes()) 
    asyncio.create_task(fill_shows()) 
    asyncio.create_task(fill_release_dates())
    asyncio.create_task(trophy_sync_loop())


@app.on_event("shutdown")
async def on_shutdown():
    await close_client()
