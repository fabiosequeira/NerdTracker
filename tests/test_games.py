"""Backend tests for game grouping and "where did you play it?" (real app, in-memory Mongo, fake IGDB).

    pip install -r requirements.txt mongomock-motor
    python tests/test_games.py backend
"""
import asyncio, os, re, sys

os.environ.update(TMDB_API_KEY="x", COMICVINE_API_KEY="x", IGDB_CLIENT_ID="x", IGDB_CLIENT_SECRET="x", HARDCOVER_API_KEY="x")
sys.path.insert(0, sys.argv[1])

import httpx
from beanie import init_beanie
from mongomock_motor import AsyncMongoMockClient  # type: ignore[import-not-found]

import app.main as main
import app.routes.games as games_route
from app.core.game_systems import SYSTEMS
from app.core.listing import _raw_collection
from app.db import Anime, Audiobook, Book, CatalogKey, Comic, Connection, Game, Manga, Movie, Session, Show, TrophyProgress, TrophySet, User
from app.services import igdb, users as usersvc

ok_count = 0
def ok(cond, msg):
    global ok_count
    assert cond, msg
    ok_count += 1


# --- a small IGDB -----------------------------------------------------------------------------
PC, PS2, PS3, PS4, PS5, GC, SWITCH = 6, 8, 9, 48, 167, 21, 130
NAMES = {PC: "PC", PS2: "PS2", PS3: "PS3", PS4: "PS4", PS5: "PS5", GC: "GameCube", SWITCH: "Switch"}
DB: dict[int, dict] = {}
def entry(id, name, platforms, type=0, edition_of=None, parent=None, n=0):
    DB[id] = {"id": id, "name": name, "game_type": type, "total_rating_count": n, "first_release_date": 1_300_000_000,
              "platforms": [{"id": p, "name": NAMES[p]} for p in platforms]}
    if edition_of: DB[id]["version_parent"] = edition_of
    if parent: DB[id]["parent_game"] = {"id": parent, "name": DB[parent]["name"]}

entry(1, "The Last of Us", [PS3], n=900)
entry(2, "The Last of Us Remastered", [PS4], type=9, parent=1, n=500)
entry(3, "The Last of Us Remastered: Day 1 Edition", [PS4], edition_of=2)
entry(4, "The Last of Us Part I", [PS5, PC], type=8, parent=1)
entry(10, "Persona 5", [PS3, PS4], n=900)
entry(11, "Persona 5 Royal", [PS4, PS5], type=10, parent=10)
entry(20, "Grand Theft Auto V", [PS3, PC], n=900)
entry(21, "Grand Theft Auto V", [PS5], type=3)                      # bundle IGDB links to nothing
entry(22, "Grand Theft Auto V Enhanced", [PC], type=10, parent=20)
entry(23, "Grand Theft Auto V: Some DLC", [PC], type=1, parent=20)
entry(30, "Mario Sunshine", [GC])
entry(40, "Switch Thing", [SWITCH])
entry(50, "Skyrim", [PS3, PC], n=10)
entry(51, "Skyrim VR", [PS4, PC], type=11, parent=50)

async def fake_query(body):
    nums = lambda s: {int(x) for x in s.split(",")}
    rows = list(DB.values())
    if m := re.search(r'search "([^"]*)"', body):
        return [g for g in rows if m[1].strip().lower() in g["name"].lower()]
    offset = int((re.search(r"offset (\d+)", body) or [0, 0])[1])
    if m := re.search(r"where id = \(([\d,]+)\)", body):
        rows = [g for g in rows if g["id"] in nums(m[1])]
    elif m := re.search(r"version_parent = \(([\d,]+)\)", body):
        rows = [g for g in rows if g.get("version_parent") in nums(m[1])
                or (g.get("parent_game", {}).get("id") in nums(m[1]) and g["game_type"] in (9, 10, 11))]
    elif m := re.search(r"name = \((.*?)\) & game_type (!?=) 3", body):
        names = re.findall(r'"([^"]*)"', m[1])
        rows = [g for g in rows if g["name"] in names and (g["game_type"] == 3) == (m[2] == "=") and "version_parent" not in g]
    else:
        raise AssertionError(f"unexpected query {body}")
    return rows[offset:]

class FakeIGDB:  # the detail lookup in POST /games/
    async def post(self, url, content=None, headers=None):
        gid = int(re.search(r"where id = (\d+)", content)[1])
        return httpx.Response(200, json=[{"id": gid, "name": DB[gid]["name"], "platforms": DB[gid]["platforms"]}])

async def fake_token(): return "t"


async def main_():
    db = AsyncMongoMockClient()["NerdTracker"]
    await init_beanie(database=db, document_models=[Movie, Show, Anime, Game, Comic, Manga, Book, Audiobook, CatalogKey, User, Session, Connection, TrophySet, TrophyProgress])
    main.app.router.on_startup.clear()
    igdb.query_games = fake_query
    games_route.get_igdb_token = fake_token
    games_route.get_client = lambda: FakeIGDB()
    await usersvc.create_user("ana", "ana-pass-1")
    await usersvc.create_user("bob", "bob-pass-1")

    ok(len({s.key for s in SYSTEMS}) == len(SYSTEMS), "system keys are unique")
    ra = [s.ra_console_id for s in SYSTEMS if s.group == "retro"]
    ok(None not in ra and len(set(ra)) == len(ra), "every retro system has its own RetroAchievements id")

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://t") as c:
        async def login(u): return {"Authorization": "Bearer " + (await c.post("/auth/login", json={"username": u, "password": f"{u}-pass-1"})).json()["token"]}
        A, B = await login("ana"), await login("bob")

        # ================= A. search groups =================
        async def search(q): return {r["title"]: r for r in (await c.get("/igdb/search/game", params={"query": q}, headers=A)).json()}
        r = await search("the last of us")
        ok(set(r) == {"The Last of Us", "The Last of Us Part I"}, f"remaster + edition folded in, remake separate: {list(r)}")
        ok(sorted(r["The Last of Us"]["ids"]) == [1, 2, 3] and r["The Last of Us"]["systems"] == ["ps4", "ps3"], "ids + systems of every version")
        ok(r["The Last of Us"]["year"] == 2011, "year is a year, not a timestamp")
        ok(set(await search("day 1 edition")) == {"The Last of Us"}, "finding only an edition still shows the game")
        ok(set(await search("persona 5")) == {"Persona 5", "Persona 5 Royal"}, "expanded game with its own name stays separate")
        r = await search("grand theft auto v")
        ok(sorted(r["Grand Theft Auto V"]["ids"]) == [20, 21, 22] and len(r) == 2, f"unlinked bundle + Enhanced folded in {r}")
        ok(list(r)[-1] == "Grand Theft Auto V: Some DLC", "add-ons last")
        ok(set(await search("skyrim")) == {"Skyrim", "Skyrim VR"}, "VR version separate")
        print("A. search groups versions of a game")

        # ================= B. systems =================
        s = (await c.get("/games/systems", headers=A)).json()
        ok([x["key"] for x in s[:6]] == ["steam", "ps5", "ps4", "ps3", "psvita", "ra:ps1"] and s[-1]["key"] == "other", "catalogue")
        sug = lambda i: c.get(f"/igdb/game/{i}/systems", headers=A)
        ok((await sug(3)).json() == ["ps4", "ps3"], "suggestions cover the whole family, from any entry")
        ok((await sug(21)).json() == ["steam", "ps5", "ps3"], "also from an unlinked bundle")
        ok((await sug(30)).json() == ["ra:gamecube"] and (await sug(40)).json() == [], "retro / none")
        ok((await sug(999)).status_code == 404, "unknown game")

        # ================= C. add / edit =================
        r = await c.post("/games/?igdb_id=1&played_on=ps4&played_on=ps3&played_on=ps4", headers=A)
        ok(r.status_code == 200 and r.json()["played_on"] == ["ps4", "ps3"], f"add with platforms {r.text[:200]}")
        ok(r.json()["platforms"] == ["PS3", "PS4"], "platforms of every version are stored")
        gid = r.json()["_id"]
        ok((await c.post("/games/?igdb_id=2&played_on=ps4", headers=A)).status_code == 409, "the remaster is the same game")
        ok((await c.post("/games/?igdb_id=4&played_on=ps5", headers=A)).status_code == 200, "the remake isn't")
        ok((await c.post("/games/?igdb_id=2&played_on=ps4", headers=B)).status_code == 200, "other users unaffected")
        ok((await c.post("/games/?igdb_id=30&played_on=gameboi", headers=A)).status_code == 422, "unknown platform rejected")
        ok((await c.get("/games/", headers=A)).json()[0]["played_on"] == ["ps4", "ps3"], "in the list")
        ok((await c.patch(f"/games/{gid}", headers=A, json={"played_on": ["ra:ps2"]})).json()["played_on"] == ["ra:ps2"], "change it")
        ok((await c.patch(f"/games/{gid}", headers=A, json={"played_on": []})).status_code == 422, "can't clear it")
        ok((await c.patch(f"/games/{gid}", headers=B, json={"played_on": ["ps3"]})).status_code == 404, "not someone else's")
        print("B/C. systems, add, edit")

        # ================= D. TEMP(game-migration) =================
        raw = _raw_collection(Game)
        ana, bob = await User.find_one(User.username == "ana"), await User.find_one(User.username == "bob")
        async def old(igdb_id, title, **kw): return (await raw.insert_one({"owner_id": ana.id, "igdb_id": igdb_id, "title": title, **kw})).inserted_id
        g22, g20, g30, g777 = await old(22, "GTA V Enhanced"), await old(20, "GTA V"), await old(30, "Sunshine"), await old(777, "Gone from IGDB")
        rows = (await c.get("/game-migration/", headers=A)).json()
        ok([[g["title"] for g in r["games"]] for r in rows] == [["GTA V", "GTA V Enhanced"], ["Gone from IGDB"], ["Sunshine"]], f"duplicates first, main entry kept, answered games left out {rows}")
        ok(rows[0]["suggested"] == ["steam", "ps5", "ps3"] and rows[1]["suggested"] == [], "suggestions")
        ok((await c.get("/game-migration/", headers=B)).json() == [], "bob has nothing to do")
        post = lambda h, *a: c.post("/game-migration/", headers=h, json=list(a))
        before = await raw.count_documents({})
        ok((await post(A, {"keep": str(g20), "remove": [str(g22)], "played_on": ["nope"]})).status_code == 422, "bad platform")
        ok((await post(A, {"keep": str(g20), "remove": [str(g20)], "played_on": ["ps3"]})).status_code == 422, "can't remove the one kept")
        ok((await post(B, {"keep": str(g20), "remove": [str(g22)], "played_on": ["ps3"]})).status_code == 404, "not someone else's games")
        bobs = (await raw.find_one({"owner_id": bob.id}))["_id"]
        ok((await post(A, {"keep": str(g20), "remove": [str(bobs)], "played_on": ["ps3"]})).status_code == 404, "can't remove someone else's game")
        ok(await raw.count_documents({}) == before and not (await raw.find_one({"_id": g20})).get("played_on"), "rejected requests change nothing")
        r = await post(A, {"keep": str(g20), "remove": [str(g22)], "played_on": ["ps3", "steam"]}, {"keep": str(g30), "played_on": ["ra:gamecube"]})
        ok(r.json() == {"saved": 2, "merged": 1}, r.text)
        ok((await raw.find_one({"_id": g20}))["played_on"] == ["steam", "ps3"] and not await raw.find_one({"_id": g22}), "merged")
        ok([r["games"][0]["title"] for r in (await c.get("/game-migration/", headers=A)).json()] == ["Gone from IGDB"], "only the rest is left")
        await post(A, {"keep": str(g777), "played_on": ["other"]})
        ok((await c.get("/game-migration/", headers=A)).json() == [], "done")
        print("D. migration of existing games")

        # ================= E. Epic Games became Steam =================
        from app.utils.epic_to_steam import epic_to_steam
        e1 = (await raw.insert_one({"owner_id": ana.id, "igdb_id": 50, "title": "Epic only", "played_on": ["epic", "ps4"],
                                    "trophy_links": [{"system": "epic", "set_id": None, "name": "x"}, {"system": "ps4", "set_id": "NPWR1_00", "name": "y"}]})).inserted_id
        e2 = (await raw.insert_one({"owner_id": bob.id, "igdb_id": 51, "title": "Both", "played_on": ["steam", "epic"]})).inserted_id
        ok((await c.post("/games/?igdb_id=40&played_on=epic", headers=A)).status_code == 422, "epic can't be picked any more")
        ok(await epic_to_steam() == 2 and await epic_to_steam() == 0, "every library, once")
        d1, d2 = await raw.find_one({"_id": e1}), await raw.find_one({"_id": e2})
        ok(d1["played_on"] == ["steam", "ps4"] and [x["system"] for x in d1["trophy_links"]] == ["ps4"], f"epic -> steam {d1}")
        ok(d2["played_on"] == ["steam"], "no duplicate steam")
        print("E. Epic Games became Steam")
    print(f"\nALL {ok_count} CHECKS PASSED")

asyncio.run(main_())
