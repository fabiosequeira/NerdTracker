"""End-to-end backend tests for the user system (real app, in-memory Mongo, providers faked).

    pip install -r requirements.txt mongomock-motor
    python tests/test_users.py backend
"""
import asyncio, io, json, os, sys

os.environ.update(TMDB_API_KEY="x", COMICVINE_API_KEY="x", IGDB_CLIENT_ID="x", IGDB_CLIENT_SECRET="x", HARDCOVER_API_KEY="x")
os.environ.pop("ADMIN_PASSWORD", None)
sys.path.insert(0, sys.argv[1])

import importlib

_mc = importlib.import_module("mongomock.collection")
_o = _mc.BulkOperationBuilder.add_replace
_mc.BulkOperationBuilder.add_replace = lambda self, *a, sort=None, **k: _o(self, *a, **k)

import httpx
from beanie import init_beanie
from bson import ObjectId, json_util
from fastapi.routing import APIRoute
# spellchecker:disable-next-line
from mongomock_motor import AsyncMongoMockClient  # type: ignore[import-not-found]
from PIL import Image  # type: ignore[import-not-found]

import app.main as main
from app.core.listing import _raw_collection
from app.models.anime import Anime
from app.models.audiobook import Audiobook
from app.models.book import Book
from app.models.catalog import CatalogKey
from app.models.comic import Comic
from app.models.game import Game
from app.models.manga import Manga
from app.models.movie import Movie
from app.models.show import Show
from app.models.trophies import Connection, TrophyProgress, TrophySet
from app.models.user import Session, User
from app.services import users as usersvc
from app.services.metadata.aggregator import AggregateResult
from app.services.metadata.registry import get_aggregator
from app.services.metadata.schema import MergedRecord

ok_count = 0
def ok(cond, msg):
    global ok_count
    assert cond, msg
    ok_count += 1


# --- fakes ------------------------------------------------------------------------------------
class R:
    def __init__(self, status, data): self.status_code, self._d = status, data
    def json(self): return self._d

class FakeTMDb:
    async def get(self, url, params=None, headers=None):
        tid = int(url.rstrip("/").split("/")[-1])
        return R(200, {"id": tid, "title": f"Film {tid}", "release_date": "2011-05-06", "genres": [{"name": "Drama"}]})

class FakeAgg:
    async def resolve(self, kind, ids, stored=None):
        isbn = ids.get("isbn_13", "9780000000002")
        rec = MergedRecord(kind=kind, title=f"Book {isbn[-4:]}", isbn_13=isbn, authors=["A. Writer"],
                           identifiers={"google_books": "g" + isbn[-6:]}, published_date="2001-02-03")
        return AggregateResult([rec], {"fake": {"status": "ok"}})


async def main_():
    db = AsyncMongoMockClient()["NerdTracker"]
    await init_beanie(database=db, document_models=[Movie, Show, Anime, Game, Comic, Manga, Book, Audiobook, CatalogKey, User, Session, Connection, TrophySet, TrophyProgress])
    main.app.router.on_startup.clear()
    main.app.dependency_overrides[get_aggregator] = lambda: FakeAgg()
    import app.routes.movies as movies_route
    movies_route.get_client = lambda: FakeTMDb()

    # ================= A. the library from before users =================
    legacy_movie = ObjectId()
    await _raw_collection(Movie).insert_one({"_id": legacy_movie, "title": "Old Movie", "tmdb_id": 11, "genres": ["Drama"], "year": 1999})
    await _raw_collection(Show).insert_one({"title": "Old Show", "tmdb_id": 22, "genres": []})
    legacy_book = ObjectId()
    await _raw_collection(Book).insert_one({"_id": legacy_book, "title": "Old Book", "isbn_13": "9781111111113", "authors": ["X"],
                                            "added_at": __import__("datetime").datetime(2024, 1, 1)})
    await _raw_collection(CatalogKey).insert_one({"key": "book:isbn13:9781111111113", "doc_id": legacy_book,
                                                  "created_at": __import__("datetime").datetime(2024, 1, 1)})
    try:
        await usersvc.ensure_owner_account(); ok(False, "should require ADMIN_PASSWORD")
    except RuntimeError as e:
        ok("ADMIN_PASSWORD" in str(e), "clear message without ADMIN_PASSWORD")
    os.environ["ADMIN_PASSWORD"] = "owner-pass-123"
    owner = await usersvc.ensure_owner_account()
    ok(owner.username == "fabioadmin" and owner.is_admin and owner.is_owner, "owner admin created as fabioadmin")
    ok(owner.id is not None, "owner account has an id")
    assert owner.id is not None
    moved = await usersvc.adopt_unowned_data(owner.id)
    ok(moved == {"movies": 1, "shows": 1, "books": 1, "catalog_keys": 1}, f"legacy data adopted {moved}")
    ok((await _raw_collection(Movie).find_one({"_id": legacy_movie}))["owner_id"] == owner.id, "movie owned by fabioadmin")
    ok((await _raw_collection(CatalogKey).find_one({}))["key"] == f"{owner.id}:book:isbn13:9781111111113", "claim key scoped")
    ok(await usersvc.adopt_unowned_data(owner.id) == {}, "second start: nothing to move")
    ok((await usersvc.ensure_owner_account()).id == owner.id, "second start: same owner, no new account")
    print("A. legacy library moved into fabioadmin")

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://t") as c:
        H = lambda tok: {"Authorization": f"Bearer {tok}"}

        # ================= B. login / sessions =================
        ok((await c.get("/movies/")).status_code == 401, "no token -> 401")
        ok((await c.get("/movies/", headers=H("garbage"))).status_code == 401, "bad token -> 401")
        ok((await c.get("/tmdb/search/movie?query=abc")).status_code == 401, "search needs login too")
        ok((await c.post("/auth/login", json={"username": "fabioadmin", "password": "nope-nope"})).status_code == 401, "wrong pw")
        ok((await c.post("/auth/login", json={"username": "ghost", "password": "whatever1"})).status_code == 401, "unknown user same 401")
        r = await c.post("/auth/login", json={"username": " FabioAdmin ", "password": "owner-pass-123"})
        ok(r.status_code == 200 and r.json()["user"]["is_owner"], "login (case/space-insensitive username)")
        ok("password_hash" not in json.dumps(r.json()), "hash never returned")
        A = r.json()["token"]
        ok((await c.get("/auth/me", headers=H(A))).json()["username"] == "fabioadmin", "/auth/me")
        s = await Session.find_one({})
        assert s is not None
        ok(s.token_hash != A and len(s.token_hash) == 64, "only token hash stored")
        for _ in range(5):
            await c.post("/auth/login", json={"username": "lockme", "password": "badbadbad"})
        ok((await c.post("/auth/login", json={"username": "lockme", "password": "badbadbad"})).status_code == 429, "lockout after 5")
        tmp = (await c.post("/auth/login", json={"username": "fabioadmin", "password": "owner-pass-123"})).json()["token"]
        ok((await c.post("/auth/logout", headers=H(tmp))).status_code == 200, "logout")
        ok((await c.get("/auth/me", headers=H(tmp))).status_code == 401, "token dead after logout")
        ok((await c.get("/auth/me", headers=H(A))).status_code == 200, "other session unaffected")
        print("B. login, sessions, lockout, logout")

        # ================= C. admin creates users =================
        r = await c.post("/users/", headers=H(A), json={"username": "Ana", "password": "ana-pass-1", "display_name": "Ana S"})
        ok(r.status_code == 201 and r.json()["username"] == "ana" and not r.json()["is_admin"], "create user")
        ana_id = r.json()["id"]
        ok((await c.post("/users/", headers=H(A), json={"username": "ana", "password": "whatever12"})).status_code == 409, "dup username")
        ok((await c.post("/users/", headers=H(A), json={"username": "a b", "password": "whatever12"})).status_code == 422, "bad username")
        ok((await c.post("/users/", headers=H(A), json={"username": "bob", "password": "short"})).status_code == 422, "short pw")
        B = (await c.post("/auth/login", json={"username": "ana", "password": "ana-pass-1"})).json()["token"]
        for path in ("/users/", "/backup/export"):
            ok((await c.get(path, headers=H(B))).status_code == 403, f"non-admin blocked from {path}")
        ok((await c.post("/users/", headers=H(B), json={"username": "evil", "password": "whatever12"})).status_code == 403, "non-admin can't create")
        lst = (await c.get("/users/", headers=H(A))).json()
        ok([u["username"] for u in lst] == ["fabioadmin", "ana"] and lst[0]["items"] == 3, "admin list with counts")
        print("C. admin user creation + permissions")

        # ================= D. isolation =================
        ok(len((await c.get("/movies/", headers=H(A))).json()) == 1, "admin sees his movie")
        ok((await c.get("/movies/", headers=H(B))).json() == [], "ana sees nothing")
        ok((await c.get(f"/movies/{legacy_movie}", headers=H(B))).status_code == 404, "ana can't open admin's movie")
        ok((await c.delete(f"/movies/{legacy_movie}", headers=H(B))).status_code == 404, "ana can't delete it")
        ok((await c.get(f"/books/{legacy_book}", headers=H(B))).status_code == 404, "ana can't open admin's book")
        ok((await c.patch(f"/books/{legacy_book}", headers=H(B), json={"notes": "hacked"})).status_code == 404, "nor edit it")
        ok((await c.post(f"/books/{legacy_book}/refresh", headers=H(B))).status_code == 404, "nor refresh it")
        ok((await c.get(f"/movies/{legacy_movie}", headers=H(A))).status_code == 200, "still there for admin")
        r = await c.post("/movies/?tmdb_id=11", headers=H(B))
        ok(r.status_code == 200 and r.json()["owner_id"] == ana_id, "ana can add the same TMDb movie to her own library")
        ok((await c.post("/movies/?tmdb_id=11", headers=H(B))).status_code == 400, "but only once")
        ok((await c.post("/movies/?tmdb_id=11", headers=H(A))).status_code == 400, "admin already has it")
        r = await c.post("/books/", headers=H(B), json={"identifiers": {"isbn_13": "9781111111113"}})
        ok(r.status_code == 201, f"ana adds the ISBN admin already owns ({r.status_code} {r.text[:120]})")
        ana_book = r.json()["_id"]
        ok((await c.post("/books/", headers=H(B), json={"identifiers": {"isbn_13": "9781111111113"}})).status_code == 409, "ana dup book 409")
        ok((await c.post("/books/", headers=H(A), json={"identifiers": {"isbn_13": "9781111111113"}})).status_code == 409, "admin dup book 409")
        ok((await c.patch(f"/books/{ana_book}", headers=H(B), json={"personal_rating": 4.5})).status_code == 200, "ana rates her book")
        ok((await c.get(f"/books/{legacy_book}", headers=H(A))).json().get("personal_rating") is None, "admin's copy untouched")
        ok([m["title"] for m in (await c.get("/movies/", headers=H(B))).json()] == ["Film 11"], "ana's list = her movie only")
        r = await c.post(f"/books/{legacy_book}/refresh", headers=H(A))
        ok(r.status_code == 200 and r.json()["item"]["owner_id"] == str(owner.id), f"refresh keeps owner {r.text[:150]}")
        ok(all(k["key"].startswith(f"{owner.id}:") for k in await _raw_collection(CatalogKey).find({"doc_id": legacy_book}).to_list(None)), "refresh claims scoped")
        print("D. libraries are isolated (movies, books, dedupe per user)")

        # ================= E. library export / import =================
        r = await c.get("/library/export", headers=H(A))
        ok(r.status_code == 200 and "attachment" in r.headers["content-disposition"], "admin exports his library")
        admin_lib = r.content
        data = json.loads(admin_lib)
        ok(data["format"] == "nerdtracker-library" and data["counts"]["movies"] == 1 and data["counts"]["books"] == 1, "export counts")
        ok("owner_id" not in admin_lib.decode(), "export has no owner ids")
        before_admin = sorted(json.dumps(d, sort_keys=True, default=str) for d in await _raw_collection(Movie).find({"owner_id": owner.id}).to_list(None))
        r = await c.post("/library/import", headers=H(B), content=admin_lib)
        ok(r.status_code == 200, f"ana imports admin's library file: {r.text[:200]}")
        ok(r.json()["items"] == {"movies": {"added": 0, "updated": 1}, "shows": {"added": 1, "updated": 0}, "books": {"added": 0, "updated": 1}},
           f"matched her existing movie/book, added the show: {r.json()}")
        ana_movies = await _raw_collection(Movie).find({"owner_id": ObjectId(ana_id)}).to_list(None)
        ok(len(ana_movies) == 1 and ana_movies[0]["_id"] != legacy_movie, "ana's copy keeps her own id, never admin's")
        ana_show = await _raw_collection(Show).find_one({"owner_id": ObjectId(ana_id)})
        admin_show = await _raw_collection(Show).find_one({"owner_id": owner.id})
        ok(ana_show["_id"] != admin_show["_id"], "taken id -> new id for ana")
        after_admin = sorted(json.dumps(d, sort_keys=True, default=str) for d in await _raw_collection(Movie).find({"owner_id": owner.id}).to_list(None))
        ok(before_admin == after_admin, "admin's library untouched by ana's import")
        ok((await c.post("/library/import", headers=H(B), content=admin_lib)).json()["items"]["shows"] == {"added": 0, "updated": 1}, "re-import: no duplicates")
        ok((await c.post("/books/", headers=H(B), json={"identifiers": {"isbn_13": "9781111111113"}})).status_code == 409, "claims rebuilt after import")
        # forged file: tries to set owner and reuse admin's id
        forged = json_util.dumps({"format": "nerdtracker-library", "version": 1, "items": {"movies": [
            {"_id": legacy_movie, "owner_id": owner.id, "title": "PWNED", "tmdb_id": 99999}]}})
        r = await c.post("/library/import?mode=merge", headers=H(B), content=forged)
        ok(r.status_code == 200, "forged file accepted only as ana's own data")
        ok((await _raw_collection(Movie).find_one({"_id": legacy_movie}))["title"] == "Old Movie", "admin's movie NOT overwritten")
        ok(await _raw_collection(Movie).find_one({"title": "PWNED", "owner_id": ObjectId(ana_id)}) is not None, "forged item landed in ana's library")
        # replace mode: own backup restores with the same ids
        own = (await c.get("/library/export", headers=H(B))).content
        ids_before = sorted(str(d["_id"]) for d in await _raw_collection(Movie).find({"owner_id": ObjectId(ana_id)}).to_list(None))
        await c.delete(f"/movies/{ids_before[0]}", headers=H(B))
        await c.post("/movies/?tmdb_id=555", headers=H(B))
        r = await c.post("/library/import?mode=replace", headers=H(B), content=own)
        ids_after = sorted(str(d["_id"]) for d in await _raw_collection(Movie).find({"owner_id": ObjectId(ana_id)}).to_list(None))
        ok(r.status_code == 200 and ids_after == ids_before, "replace restore: same ids, extra item gone")
        ok(len((await c.get("/movies/", headers=H(A))).json()) == 1, "admin still has exactly his movie")
        bad = [(b"nope", "valid JSON"), (b'{"format":"nerdtracker-backup","version":1,"collections":{}}', "full database backup"),
               (json_util.dumps({"format": "nerdtracker-library", "version": 1, "items": {"users": []}}).encode(), "Unknown section"),
               (json_util.dumps({"format": "nerdtracker-library", "version": 1, "items": {"movies": [{"tmdb_id": 1}]}}).encode(), "invalid")]
        n_before = await _raw_collection(Movie).count_documents({})
        for body, why in bad:
            r = await c.post("/library/import?mode=replace", headers=H(B), content=body)
            ok(r.status_code == 400 and why in r.json()["detail"], f"rejected: {why} -> {r.text}")
        ok(await _raw_collection(Movie).count_documents({}) == n_before, "rejected files change nothing (even in replace mode)")
        print("E. per-user export/import (merge, replace, forged ids, bad files)")

        # ================= G. avatars =================
        img = Image.new("RGB", (3000, 2000), (200, 30, 30)); buf = io.BytesIO(); img.save(buf, "JPEG", quality=70)
        r = await c.put("/auth/me/avatar", headers={**H(B), "Content-Type": "image/jpeg"}, content=buf.getvalue())
        ok(r.status_code == 200 and r.json()["avatar_url"].endswith("?v=1"), f"upload avatar {r.text[:100]}")
        pic = await c.get(r.json()["avatar_url"])  # public, no token
        out = Image.open(io.BytesIO(pic.content))
        ok(pic.status_code == 200 and out.format == "WEBP" and out.size == (256, 256), "served as 256x256 webp")
        ok("immutable" in pic.headers["cache-control"], "cached")
        big = os.urandom(2 * 1024 * 1024 + 10)
        ok((await c.put("/auth/me/avatar", headers=H(B), content=big)).status_code == 413, ">2MB rejected")
        ok((await c.put("/auth/me/avatar", headers=H(B), content=b"not an image at all")).status_code == 415, "non-image rejected")
        png = io.BytesIO(); Image.new("RGBA", (300, 900), (0, 0, 0, 0)).save(png, "PNG")
        r = await c.put("/auth/me/avatar", headers=H(B), content=png.getvalue())
        ok(r.json()["avatar_url"].endswith("?v=2"), "re-upload bumps version")
        ok((await c.put("/auth/me/avatar", content=png.getvalue())).status_code == 401, "upload needs login")
        ok((await c.delete("/auth/me/avatar", headers=H(B))).json()["avatar_url"] is None, "remove avatar")
        ok((await c.get(f"/users/{ana_id}/avatar?v=2")).status_code == 404, "gone")
        await c.put("/auth/me/avatar", headers=H(B), content=buf.getvalue())
        print("G. avatars: crop to 256 webp, 2MB limit, type check")

        # ================= H. own profile / password =================
        ok((await c.patch("/auth/me", headers=H(B), json={"display_name": "  Ana Sousa "})).json()["display_name"] == "Ana Sousa", "display name")
        ok((await c.patch("/auth/me", headers=H(B), json={"is_admin": True})).status_code == 422, "can't make yourself admin via /me")
        # library tabs: all on by default, per user
        await _raw_collection(User).update_one({"_id": owner.id}, {"$unset": {"hidden_tabs": ""}})  # account from before this setting
        ok((await c.get("/auth/me", headers=H(A))).json()["hidden_tabs"] == [], "older account: every tab on")
        ok((await c.get("/auth/me", headers=H(B))).json()["hidden_tabs"] == [], "new user: every tab on")
        r = await c.patch("/auth/me", headers=H(B), json={"hidden_tabs": ["manga", "comics", "manga"]})
        ok(r.status_code == 200 and r.json()["hidden_tabs"] == ["comics", "manga"], f"hide tabs {r.text[:150]}")
        ok(r.json()["display_name"] == "Ana Sousa", "name untouched by a tabs change")
        ok((await c.patch("/auth/me", headers=H(B), json={"display_name": "Ana Sousa"})).json()["hidden_tabs"] == ["comics", "manga"], "tabs untouched by a name change")
        ok((await c.get("/auth/me", headers=H(B))).json()["hidden_tabs"] == ["comics", "manga"], "hidden tabs are remembered")
        ok((await c.get("/auth/me", headers=H(A))).json()["hidden_tabs"] == [], "other users unaffected")
        ok((await c.patch("/auth/me", headers=H(B), json={"hidden_tabs": ["nope"]})).status_code == 422, "unknown tab rejected")
        every = ["movies", "shows", "documentaries", "anime", "games", "comics", "manga", "books", "audiobooks"]
        ok((await c.patch("/auth/me", headers=H(B), json={"hidden_tabs": every})).status_code == 422, "can't hide every tab")
        ok((await c.patch("/auth/me", headers=H(B), json={"hidden_tabs": []})).json()["hidden_tabs"] == [], "all back on")
        B2 = (await c.post("/auth/login", json={"username": "ana", "password": "ana-pass-1"})).json()["token"]
        ok((await c.post("/auth/me/password", headers=H(B), json={"current_password": "wrong", "new_password": "ana-pass-2"})).status_code == 403, "wrong current pw")
        ok((await c.post("/auth/me/password", headers=H(B), json={"current_password": "ana-pass-1", "new_password": "ana-pass-2"})).status_code == 200, "change pw")
        ok((await c.get("/auth/me", headers=H(B))).status_code == 200, "this device stays logged in")
        ok((await c.get("/auth/me", headers=H(B2))).status_code == 401, "other devices logged out")
        ok((await c.post("/auth/login", json={"username": "ana", "password": "ana-pass-1"})).status_code == 401, "old pw dead")
        print("H. profile + password change")

        # ================= F. admin tools =================
        ok((await c.post(f"/users/{ana_id}/password", headers=H(A), json={"password": "reset-pass-9"})).status_code == 200, "admin resets ana")
        ok((await c.get("/auth/me", headers=H(B))).status_code == 401, "ana logged out by reset")
        B = (await c.post("/auth/login", json={"username": "ana", "password": "reset-pass-9"})).json()["token"]
        ok((await c.patch(f"/users/{ana_id}", headers=H(A), json={"is_admin": True})).json()["is_admin"], "promote ana")
        ok((await c.get("/users/", headers=H(B))).status_code == 200, "ana now has admin pages")
        ok((await c.patch(f"/users/{owner.id}", headers=H(B), json={"is_admin": False})).status_code == 403, "nobody demotes the owner")
        ok((await c.delete(f"/users/{owner.id}", headers=H(B))).status_code == 403, "nobody deletes the owner")
        ok((await c.post(f"/users/{owner.id}/password", headers=H(B), json={"password": "takeover-1"})).status_code == 403, "nobody resets the owner's pw")
        ok((await c.patch(f"/users/{ana_id}", headers=H(B), json={"is_admin": False})).status_code == 403, "no changing your own admin flag")
        ok((await c.delete(f"/users/{ana_id}", headers=H(B))).status_code == 403, "no deleting yourself")
        ok((await c.delete(f"/users/{owner.id}", headers=H(A))).status_code == 403, "owner can't delete himself either")
        r = await c.post("/users/", headers=H(B), json={"username": "carl", "password": "carl-pass-1"})
        ok(r.status_code == 201, "second admin can create users")
        carl = r.json()["id"]
        ok((await c.patch(f"/users/{ana_id}", headers=H(A), json={"is_admin": False})).json()["is_admin"] is False, "owner demotes ana")
        ok((await c.get("/users/", headers=H(B))).status_code == 403, "ana lost admin immediately")
        ana_items_before = await _raw_collection(Movie).count_documents({"owner_id": ObjectId(ana_id)})
        ok(ana_items_before > 0, "ana has items")
        r = await c.delete(f"/users/{ana_id}", headers=H(A))
        ok(r.status_code == 200, "delete ana")
        for m in (Movie, Show, Book):
            ok(await _raw_collection(m).count_documents({"owner_id": ObjectId(ana_id)}) == 0, f"ana's {m.__name__} gone")
        ok(await _raw_collection(CatalogKey).count_documents({"key": {"$regex": f"^{ana_id}:"}}) == 0, "ana's claim keys gone")
        ok(await Session.find({"user_id": ObjectId(ana_id)}).count() == 0, "ana's sessions gone")
        ok(await db["avatars"].count_documents({"_id": ObjectId(ana_id)}) == 0, "ana's avatar gone")
        ok((await c.get("/auth/me", headers=H(B))).status_code == 401, "ana's token dead")
        ok(len((await c.get("/movies/", headers=H(A))).json()) == 1 and (await c.get(f"/books/{legacy_book}", headers=H(A))).status_code == 200, "admin's library intact")
        print("F. admin tools + owner protections + cascade delete")

        # ================= I. full database backup =================
        r = await c.get("/backup/export", headers=H(A))
        full = json.loads(r.content)
        ok(set(full["collections"]) >= {"users", "movies", "books", "catalog_keys"} and "sessions" not in full["collections"], "full export: users yes, sessions no")
        ok(any(u["username"] == "carl" for u in full["collections"]["users"]), "carl in backup")
        await c.post("/movies/?tmdb_id=777", headers=H(A))
        r = await c.post("/backup/import", headers=H(A), content=r.content)
        ok(r.status_code == 200 and r.json()["relogin"] is False, "full restore, still logged in")
        ok(len((await c.get("/movies/", headers=H(A))).json()) == 1, "movie added after backup removed by replace")
        no_admin = json_util.dumps({"format": "nerdtracker-backup", "version": 1, "collections": {"users": [{"_id": ObjectId(), "username": "x", "is_admin": False}]}})
        ok((await c.post("/backup/import", headers=H(A), content=no_admin)).status_code == 400, "backup without admin refused")
        # a backup from before users: items with no owner
        old = json_util.dumps({"format": "nerdtracker-backup", "version": 1, "collections": {
            "movies": [{"_id": ObjectId(), "title": "From 2025", "tmdb_id": 5}],
            "catalog_keys": [{"_id": ObjectId(), "key": "book:isbn13:9782222222224", "doc_id": ObjectId(), "created_at": {"$date": "2025-01-01T00:00:00Z"}}]}})
        r = await c.post("/backup/import", headers=H(A), content=old)
        ok(r.status_code == 200, f"old-format restore {r.text[:200]}")
        ok([m["title"] for m in (await c.get("/movies/", headers=H(A))).json()] == ["From 2025"], "old backup's items adopted by the owner")
        ok((await _raw_collection(CatalogKey).find_one({}))["key"].startswith(f"{owner.id}:"), "old claim keys scoped")
        C = (await c.post("/auth/login", json={"username": "carl", "password": "carl-pass-1"})).json()["token"]
        ok((await c.get("/movies/", headers=H(C))).json() == [], "carl's library still empty after restores")
        print("I. full database backup (admin only, users kept, sessions excluded, old backups adopted)")

    # ================= J. route audit =================
    def deps(d):
        out = set()
        for x in d.dependencies:
            out.add(x.call.__name__); out |= deps(x)
        return out
    open_routes = sorted(r.path for r in main.app.routes if isinstance(r, APIRoute) and "current_user" not in deps(r.dependant))
    ok(open_routes == ["/auth/login", "/users/{user_id}/avatar"], f"only login + avatar are public: {open_routes}")
    print("J. route audit: only login and avatar images are public")
    print(f"\nALL {ok_count} CHECKS PASSED")

asyncio.run(main_())
