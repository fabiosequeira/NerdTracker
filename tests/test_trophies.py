"""Backend tests for connected accounts and trophies (real app, in-memory Mongo, fake Steam / PSN / RA).

    pip install -r requirements.txt mongomock-motor
    python tests/test_trophies.py backend
"""
import asyncio, json, os, sys

os.environ.update(TMDB_API_KEY="x", COMICVINE_API_KEY="x", IGDB_CLIENT_ID="x", IGDB_CLIENT_SECRET="x", HARDCOVER_API_KEY="x",
                  STEAM_API_KEY="server-steam-key", CONNECTIONS_KEY="")
sys.path.insert(0, sys.argv[1])

import httpx
from beanie import init_beanie
from mongomock_motor import AsyncMongoMockClient  # type: ignore[import-not-found]

import app.main as main
from app.core.listing import _raw_collection
from app.db import Anime, Audiobook, Book, CatalogKey, Comic, Connection, Game, Manga, Movie, Session, Show, TrophyProgress, TrophySet, User
from app.models.trophies import Title
from app.services import users as usersvc
from app.services.trophies import base, psn, retro, steam, sync
from app.services.trophies.matching import find, normal

ok_count = 0
def ok(cond, msg):
    global ok_count
    assert cond, msg
    ok_count += 1


# --- fake services ----------------------------------------------------------------------------
calls: list[str] = []
state = {"psn_activity": "2024-01-02T03:04:05Z", "psn_login": True, "psn_dlc": False, "steam_private": False, "psn_down": False,
         "ps4_on": False, "ps4_users": ["1a2b3c4d"]}
STEAM_ID, NPSSO = "76561190000000001", "a" * 64

def psn_trophies(full):
    rows = [(0, "platinum", "default"), (1, "gold", "default"), (2, "bronze", "001")] + ([(3, "silver", "001")] if state["psn_dlc"] else [])
    if full:
        return [{"trophyId": i, "trophyHidden": i == 1, "trophyType": g, "trophyName": f"T{i}", "trophyDetail": f"Do {i}",
                 "trophyIconUrl": f"https://i/{i}.png", "trophyGroupId": grp} for i, g, grp in rows]
    return [{"trophyId": i, "earned": i == 1, "trophyType": g, "trophyEarnedRate": "12.5",
             **({"earnedDateTime": "2020-05-06T07:08:09Z"} if i == 1 else {})} for i, g, _ in rows]

async def fake_json(label, url, *, params=None, headers=None):
    p = params or {}
    calls.append(url)
    if "steampowered" in url:
        if "GetGameAchievements" in url:
            return 200, {"response": {"achievements": [
                {"internal_name": "A.1", "localized_name": "First", "localized_desc": "Start", "icon": "a.jpg", "hidden": False, "player_percent_unlocked": "81.9"},
                {"internal_name": "$B", "localized_name": "Second", "localized_desc": "End", "icon": "b.jpg", "hidden": True, "player_percent_unlocked": "1.2"}]}}
        assert p["key"] == "server-steam-key"
        if "ResolveVanityURL" in url: return 200, {"response": {"steamid": STEAM_ID} if p["vanityurl"] == "ana" else {"message": "No match"}}
        if "GetPlayerSummaries" in url: return 200, {"response": {"players": [{"personaname": "Ana"}] if p["steamids"] == STEAM_ID else []}}
        if "GetOwnedGames" in url:
            return 200, {"response": {} if state["steam_private"] else {"game_count": 2, "games": [
                {"appid": 72850, "name": "The Elder Scrolls V: Skyrim", "rtime_last_played": 5}, {"appid": 489830, "name": "Skyrim Special Edition", "rtime_last_played": 9}]}}
        if "GetPlayerAchievements" in url and p["appid"] not in ("72850", "489830"):  # what Steam says for a game you don't have
            return 403, {"playerstats": {"error": "Profile is not public", "success": False}}
        if "GetPlayerAchievements" in url: return 200, {"playerstats": {"achievements": [{"apiname": "A.1", "achieved": 1, "unlocktime": 1600000000}, {"apiname": "$B", "achieved": 0}]}}
    if "retroachievements" in url:
        if p["y"] != "ra-key": return 401, None
        if "GetUserProfile" in url: return (200, {"User": "AnaRA", "ULID": "ULID1"}) if p["u"] == "ana" else (404, None)
        if "GetUserCompletionProgress" in url: return 200, {"Total": 1, "Results": [{"GameID": 7, "Title": "Legend of Zelda, The: Ocarina of Time", "ConsoleID": 2, "MostRecentAwardedDate": "2023-10-27T02:52:34+00:00"}]}
        if "GetGameList" in url: return 200, [{"ID": 8, "Title": "~Hack~ Legend of Zelda, The: Ocarina of Time"}, {"ID": 7, "Title": "Legend of Zelda, The: Ocarina of Time"}, {"ID": 9, "Title": "Super Mario 64"}]
        if "GetGameInfoAndUserProgress" in url: return 200, {"ID": 7, "Title": "Zelda", "NumDistinctPlayers": 200, "Achievements": {
            "2": {"ID": 2, "Title": "Second", "Description": "d", "Points": 5, "BadgeName": "222", "DisplayOrder": 2, "NumAwarded": 10},
            "1": {"ID": 1, "Title": "First", "Description": "d", "Points": 3, "BadgeName": "111", "DisplayOrder": 1, "NumAwarded": 100, "DateEarned": "2016-03-12 17:47:29", "DateEarnedHardcore": "2016-03-12 17:47:29"}}}
    if "playstation" in url:
        if state["psn_down"]: raise base.ServiceError("PSN is down")
        if not state["psn_login"] or headers["Authorization"] not in ("Bearer acc1", "Bearer acc2"): return 401, {}
        if "profile2" in url: return 200, {"profile": {"onlineId": "Ana_PSN", "accountId": "123"}}
        if url.endswith("trophyTitles"):
            if p["offset"] == 0: return 200, {"nextOffset": 1, "trophyTitles": [{"npCommunicationId": "NPWR1_00", "trophyTitleName": "The Last of Us™ Remastered", "trophyTitlePlatform": "PS4", "npServiceName": "trophy", "lastUpdatedDateTime": state["psn_activity"]}]}
            return 200, {"trophyTitles": [{"npCommunicationId": "NPWR2_00", "trophyTitleName": "Other Game", "trophyTitlePlatform": "PS5", "npServiceName": "trophy2", "lastUpdatedDateTime": "2021-01-01T00:00:00Z"}]}
        if url.endswith("trophyGroups"): return 200, {"trophyGroups": [{"trophyGroupId": "default", "trophyGroupName": "x"}, {"trophyGroupId": "001", "trophyGroupName": "Left Behind"}]}
        if url.endswith("all/trophies") and "users/me" in url and "NPWR9_00" in url: return 403, {}  # never played on this account
        if url.endswith("all/trophies"): return 200, {"trophies": psn_trophies("users/me" not in url)}
    raise AssertionError(f"unexpected call {url}")

async def fake_auth(method, path, **kw):
    if path == "authorize":
        good = kw["headers"]["Cookie"] == f"npsso={NPSSO}"
        return httpx.Response(302, headers={"location": f"{psn.REDIRECT}/?code=v3.X&cid=1" if good else "https://my.account.sony.com/?error=login_required"})
    form = kw["data"]
    calls.append(form["grant_type"])
    if form["grant_type"] == "refresh_token":
        return httpx.Response(200 if state["psn_login"] else 400, json={"access_token": "acc2", "expires_in": 3600, "refresh_token": "ref2"})
    return httpx.Response(200, json={"access_token": "acc1", "expires_in": 3600, "refresh_token": "ref1"})

async def settle():
    while sync._tasks: await asyncio.gather(*list(sync._tasks))


async def main_():
    db = AsyncMongoMockClient()["NerdTracker"]
    await init_beanie(database=db, document_models=[Movie, Show, Anime, Game, Comic, Manga, Book, Audiobook, CatalogKey, User, Session, Connection, TrophySet, TrophyProgress])
    main.app.router.on_startup.clear()
    for m in (steam, retro, psn): m.get_json = fake_json
    psn._auth = fake_auth
    for s in sync.SERVICES.values(): s.pause = 0
    class Fam:
        def __init__(self, i, *names): self.members = [{"id": i, "name": n} for n in names]; self.primary = self.members[0]; self.ids = [i]
    async def fams(ids): return {i: f for i, f in {1: Fam(1, "The Last of Us", "The Last of Us Remastered"), 2: Fam(2, "Skyrim"), 5: Fam(5, "Grand Theft Auto V")}.items() if i in ids}
    async def apps(ids): return {k: v for k, v in {2: ["72850", "489830"], 5: ["271590"]}.items() if k in ids}
    sync.families_of, sync.steam_apps_of = fams, apps
    await usersvc.create_user("ana", "ana-pass-1", is_owner=True); await usersvc.create_user("bob", "bob-pass-1")
    ana = await User.find_one(User.username == "ana")
    async def game(i, title, *on): return str((await _raw_collection(Game).insert_one({"owner_id": ana.id, "igdb_id": i, "title": title, "played_on": list(on)})).inserted_id)
    tlou, sky = await game(1, "The Last of Us", "ps4", "other"), await game(2, "Skyrim", "steam")
    gta = await game(5, "Grand Theft Auto V", "steam")  # marked Steam, but not in the Steam library
    zelda, odd = await game(3, "The Legend of Zelda: Ocarina of Time", "ra:n64"), await game(4, "Something Odd", "ps5")

    # ================= A. matching =================
    T = lambda n, a=0: Title(set_id=n, name=n, activity=a)
    ok(normal("God of War™ Trophies") == normal("God of War") and normal("Ratchet & Clank") == normal("Ratchet and Clank"), "normal names")
    ok(normal("Hades PS4 & PS5") == "hades" and normal("Final Fantasy VII") != normal("Final Fantasy VIII"), "platform suffix")
    ok(find(["Mega Man 2"], [T("Rockman 2 | Mega Man 2")]) is not None, "alternative titles")
    ok(find(["Persona 5"], [T("Persona 5 Royal")]) is None and find(["Doom"], [T("Doom Eternal")]) is None, "similar isn't the same")
    ok(find(["Dark Souls"], [T("Dark Souls Remastered", 1), T("DARK SOULS", 0)]).name == "DARK SOULS", "exact name wins")

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://t") as c:
        async def login(u): return {"Authorization": "Bearer " + (await c.post("/auth/login", json={"username": u, "password": f"{u}-pass-1"})).json()["token"]}
        A, B = await login("ana"), await login("bob")
        conns = lambda h: c.get("/connections/", headers=h)
        async def conn(h, name): return next(x for x in (await conns(h)).json() if x["service"] == name)
        trophies = lambda g, h=A: c.get(f"/games/{g}/trophies", headers=h)

        # ================= B. connecting =================
        ok("CONNECTIONS_KEY" in (await conn(A, "psn"))["unavailable"] and (await conn(A, "steam"))["unavailable"] is None, "PSN needs the encryption key")
        ok((await c.post("/connections/psn", headers=A, json={"npsso": NPSSO})).status_code == 503, "can't store a login unencrypted")
        os.environ["CONNECTIONS_KEY"] = "some long random text"
        s = (await trophies(tlou)).json()
        ok([(x["system"], x["service"], x["connected"]) for x in s] == [("ps4", "psn", False), ("other", None, False)], "sections before connecting")
        for body, why in [({"npsso": "short"}, "isn't an NPSSO"), ({"npsso": "b" * 64}, "didn't accept")]:
            r = await c.post("/connections/psn", headers=A, json=body); ok(r.status_code == 400 and why in r.json()["detail"], r.text)
        r = await c.post("/connections/psn", headers=A, json={"npsso": json.dumps({"npsso": NPSSO})})
        ok(r.status_code == 200 and r.json()["account"]["name"] == "Ana_PSN" and r.json()["account"]["games"] == 2, r.text)
        await settle()
        raw = await _raw_collection(Connection).find_one({"service": "psn"})
        ok("ref1" not in str(raw) and NPSSO not in str(raw) and "acc1" not in str(raw), "login is encrypted, NPSSO not stored")
        ok("secret" not in (await conns(A)).text and raw["secret"] not in (await conns(A)).text, "never sent to the browser")
        ok((await conn(A, "psn"))["account"]["last_sync_at"] and (await conn(A, "psn"))["account"]["error"] is None, "synced")
        ok((await conn(B, "psn"))["account"] is None, "bob isn't connected")

        ok((await c.post("/connections/steam", headers=A, json={"profile": "https://evil.com/id/ana"})).status_code == 400, "not a Steam link")
        ok((await c.post("/connections/steam", headers=A, json={"profile": "nobody"})).status_code == 400, "unknown profile")
        state["steam_private"] = True
        ok("Public" in (await c.post("/connections/steam", headers=A, json={"profile": "ana"})).json()["detail"], "private profile explained")
        state["steam_private"] = False
        ok((await c.post("/connections/steam", headers=A, json={"profile": "https://steamcommunity.com/id/ana/"})).status_code == 200, "steam by link")
        ok("key" in (await c.post("/connections/retroachievements", headers=A, json={"username": "ana", "key": "bad"})).json()["detail"], "bad RA key")
        ok((await c.post("/connections/retroachievements", headers=A, json={"username": "ana", "key": "ra-key"})).json()["account"]["name"] == "AnaRA", "RA")
        ok((await c.post("/connections/epic", headers=A, json={})).status_code == 404, "unknown service")
        await settle()
        print("A/B. matching, connecting, secrets")

        # ================= C. trophies =================
        n = len(calls)
        p = (await trophies(tlou)).json()[0]
        ok(p["link"]["set_id"] == "NPWR1_00" and len(p["trophies"]) == 3, f"matched through another version's name {p}")
        t0, t1, t2 = p["trophies"]
        ok((t1["earned"], t1["earned_at"], t1["grade"], t1["hidden"], t1["rarity"]) == (True, "2020-05-06T07:08:09Z", "gold", True, 12.5), str(t1))
        ok(not t0["earned"] and t0["grade"] == "platinum" and t0["icon"] == "https://i/0.png" and t2["group"] == "Left Behind" and t0["group"] == "", "unearned, groups")
        s = (await trophies(sky)).json()[0]
        ok(s["link"]["set_id"] == "489830", "of two owned versions, the one played last")
        ok([(x["id"], x["earned"], x["rarity"]) for x in s["trophies"]] == [("A.1", True, 81.9), ("$B", False, 1.2)], "steam, ids with dots and dollars")
        ok(s["owned"] is True and p["owned"] is None, "owned is only known for Steam")
        ok(s["trophies"][0]["icon"].endswith("/489830/a.jpg") and s["trophies"][0]["earned_at"] == "2020-09-13T12:26:40Z", "steam icon + date")
        r = (await trophies(zelda)).json()[0]
        ok(r["link"]["set_id"] == "7" and [x["name"] for x in r["trophies"]] == ["First", "Second"], "RA: not the hack, in order")
        ok(r["trophies"][0]["hardcore"] and r["trophies"][0]["rarity"] == 50.0 and r["trophies"][1]["points"] == 5, "RA details")
        ok(len(calls) == n, "reading never asks a service")
        g = await c.post(f"/games/{gta}/trophies/sync", headers=A)
        ok(g.status_code == 200, f"a Steam game you don't have is no error {g.text[:200]}")
        g = g.json()[0]
        ok(g["owned"] is False and len(g["trophies"]) == 2 and not any(x["earned"] for x in g["trophies"]), f"shown, nothing earned, marked not owned {g}")
        ok((await conn(A, "steam"))["account"]["error"] is None, "the account sync didn't fail either")
        ok((await trophies(tlou, B)).status_code == 404, "not someone else's")

        # ================= D. later syncs =================
        async def resync(): await c.post("/connections/psn/sync", headers=A); await settle()
        n = len(calls); await resync()
        ok(not [x for x in calls[n:] if "NPWR" in x], "nothing changed: no game is fetched again")
        state["psn_activity"] = "2024-02-02T03:04:05Z"; n = len(calls); await resync()
        ok(len([x for x in calls[n:] if "NPWR" in x]) == 1, "changed game: progress only, list is known")
        state.update(psn_activity="2024-03-02T03:04:05Z", psn_dlc=True); await resync()
        ok(len((await trophies(tlou)).json()[0]["trophies"]) == 4, "new DLC trophies noticed")
        state["psn_down"] = True; await resync()
        ok((await conn(A, "psn"))["account"]["error"] == "PSN is down" and len((await trophies(tlou)).json()[0]["trophies"]) == 4, "service down: error shown, trophies stay")
        ok((await c.post(f"/games/{tlou}/trophies/sync", headers=A)).status_code == 502, "refresh reports it")
        state["psn_down"] = False
        from app.core.secrets import decrypt, encrypt
        row = await _raw_collection(Connection).find_one({"service": "psn"})
        await _raw_collection(Connection).update_one({"_id": row["_id"]}, {"$set": {"secret": encrypt({**decrypt(row["secret"]), "access_until": 0})}})
        await resync()
        ok(decrypt((await _raw_collection(Connection).find_one({"service": "psn"}))["secret"])["refresh"] == "ref2", "renewed login is saved")
        ok((await conn(A, "psn"))["account"]["error"] is None, "and works")
        state["psn_login"] = False; await resync()
        ok((await conn(A, "psn"))["account"]["needs_login"], "expired login reported"); state["psn_login"] = True
        print("C/D. trophies, incremental sync, errors")

        # ================= G. a jailbroken PS4, over GoldHEN's FTP =================
        import sqlite3, tempfile
        from datetime import timedelta
        from app.services.trophies import ps4
        def console_file():
            fd, path = tempfile.mkstemp(suffix=".db"); os.close(fd)
            db = sqlite3.connect(path)
            db.executescript("""
                CREATE TABLE tbl_trophy_title (trophy_title_id TEXT, title TEXT, time_last_update TEXT, time_last_unlocked TEXT);
                CREATE TABLE tbl_trophy_group (trophy_title_id TEXT, groupid INTEGER, title TEXT);
                CREATE TABLE tbl_trophy_flag (trophy_title_id TEXT, trophyid INTEGER, groupid INTEGER, unlocked INTEGER, time_unlocked TEXT,
                                              time_unlocked_uc TEXT, grade INTEGER, hidden INTEGER, title TEXT, description TEXT);""")
            never = "0001-01-01T00:00:00.00Z"
            db.executemany("INSERT INTO tbl_trophy_title VALUES (?,?,?,?)", [
                ("NPWR1_00", "The Last of Us Remastered", "2024-05-01T00:00:00.00Z", never), ("NPWR9_00", "Offline Game Trophies", "2024-06-01T00:00:00.00Z", never)])
            db.executemany("INSERT INTO tbl_trophy_group VALUES (?,?,?)", [("NPWR1_00", 1, "Left Behind"), ("NPWR9_00", 1, "Extra")])
            db.executemany("INSERT INTO tbl_trophy_flag VALUES (?,?,?,?,?,?,?,?,?,?)", [
                ("NPWR1_00", 0, -1, 1, "2024-04-01T10:00:00.00Z", "2024-04-01T10:00:00.12Z", 1, 0, "Plat", "All"),
                ("NPWR1_00", 1, -1, 1, "2019-01-01T10:00:00.00Z", "2019-01-01T10:00:00.12Z", 2, 1, "Gold", "G"),
                ("NPWR1_00", 2, 1, 0, never, never, 4, 0, "B", "B"),
                ("NPWR9_00", 0, -1, 1, "2024-06-01T09:00:00.00Z", never, 4, 0, "Started", "Start it"),
                ("NPWR9_00", 1, -1, 0, never, never, 2, 1, "Secret", "Shh"),
                ("NPWR9_00", 2, 1, 1, never, "2024-06-02T09:00:00.50Z", 3, 0, "Extra one", "DLC")])
            db.commit(); db.close()
            data = open(path, "rb").read(); os.unlink(path)
            return data
        def fake_download(where):
            if not state["ps4_on"]: raise base.Unreachable("off")
            assert (where.host, where.port, where.user) == ("192.168.1.50", 2121, "1a2b3c4d"), where
            return console_file()
        def fake_users(where):
            if not state["ps4_on"]: raise base.Unreachable("off")
            return state["ps4_users"]
        ps4._download, ps4._users = fake_download, fake_users
        ps4conn = lambda **f: c.post("/connections/ps4", headers=A, json=f)
        for address in ("8.8.8.8", "127.0.0.1", "ps4.local", "192.168.1.50:99999"):
            ok((await ps4conn(address=address)).status_code == 400, f"refused address {address}")
        ok((await ps4conn(address="192.168.1.50", user="nope")).status_code == 400, "bad user folder")
        r = await ps4conn(address="192.168.1.50")
        ok(r.status_code == 400 and "user folder" in r.json()["detail"], "off and no user folder: can't find it")
        r = await ps4conn(address="192.168.1.50", user="1a2b3c4d"); await settle()
        ok(r.status_code == 200 and r.json()["account"]["offline_since"] and not r.json()["account"]["last_sync_at"], f"can be connected while off {r.text}")
        state.update(ps4_on=True, ps4_users=["1a2b3c4d", "ffffffff"])
        ok("several users" in (await ps4conn(address="192.168.1.50")).json()["detail"], "several users: asks which")
        state["ps4_users"] = ["1a2b3c4d"]
        r = await ps4conn(address="192.168.1.50:2121"); await settle()
        a = (await conn(A, "ps4"))["account"]
        ok(r.status_code == 200 and "1a2b3c4d" in a["name"] and a["games"] == 2 and a["last_sync_at"] and not a["offline_since"], f"found the user, synced {a}")
        p = (await trophies(tlou)).json()[0]
        ok(p["service_label"] == "PlayStation Network" and [x["name"] for x in p["trophies"]][:2] == ["T0", "T1"] and p["trophies"][0]["icon"], "PSN's list stays (icons, names)")
        ok([x["earned"] for x in p["trophies"]][:3] == [True, True, False], "earned on the console or on PSN")
        ok(p["trophies"][1]["earned_at"] == "2019-01-01T10:00:00Z" and p["trophies"][0]["earned_at"] == "2024-04-01T10:00:00Z", "earliest date wins")
        off = await game(6, "Offline Game", "ps4")
        r = await c.post(f"/games/{off}/trophies/sync", headers=A)
        o = r.json()[0]
        ok(r.status_code == 200 and o["link"]["set_id"] == "NPWR9_00", f"linked from the console's list {r.text[:300]}")
        ok([(x["name"], x["grade"], x["group"], x["hidden"], x["earned"], x["icon"]) for x in o["trophies"]] == [
            ("Started", "bronze", "", False, True, None), ("Secret", "gold", "", True, False, None), ("Extra one", "silver", "Extra", False, True, None)], str(o["trophies"]))
        ok(o["trophies"][2]["earned_at"] == "2024-06-02T09:00:00.500000Z" or o["trophies"][2]["earned_at"].startswith("2024-06-02T09:00:00"), "console time used when the other is empty")
        ok((await TrophySet.find_one(TrophySet.key == "psn:NPWR9_00")).partial, "a console-only list is partial")
        state["ps4_on"] = False
        await c.post("/connections/ps4/sync", headers=A); await settle()
        a = (await conn(A, "ps4"))["account"]
        ok(a["offline_since"] and a["error"] is None and a["last_sync_at"], f"off: no error, last read kept {a}")
        r = await c.post(f"/games/{off}/trophies/sync", headers=A)  # PSN is asked too, and (here) knows this game
        ok(r.status_code == 200 and r.json()[0]["trophies"] and [x["earned"] for x in r.json()[0]["trophies"]][0], "refresh while off: no error, what the console said stays")
        row = await Connection.find_one({"service": "ps4"}); psn_row = await Connection.find_one({"service": "psn"})
        ok(not sync._due(row, sync.SERVICES["ps4"]), "just tried: not due")
        ago = sync.utcnow() - timedelta(minutes=10)
        row.last_attempt_at = row.last_sync_at = psn_row.last_sync_at = psn_row.last_attempt_at = ago
        ok(sync._due(row, sync.SERVICES["ps4"]) and not sync._due(psn_row, sync.SERVICES["psn"]), "the console is looked at every 10 minutes, PSN every few hours")
        state["ps4_on"] = True
        await c.post("/connections/ps4/sync", headers=A); await settle()
        ok(not (await conn(A, "ps4"))["account"]["offline_since"], "back on")
        await resync()
        s9 = await TrophySet.find_one(TrophySet.key == "psn:NPWR9_00")
        ok(not s9.partial and s9.trophies[0].icon, "PSN replaces a console-only list, also for a game the PSN account never played")
        o = (await trophies(off)).json()[0]
        ok(o["trophies"][0]["earned"] and o["trophies"][0]["icon"], "with PSN's icons and the console's progress")
        await c.post("/connections/ps4/sync", headers=A); await settle()
        ok(not (await TrophySet.find_one(TrophySet.key == "psn:NPWR9_00")).partial, "and the console doesn't put it back")
        state["ps4_on"] = False
        n = await TrophyProgress.find({"source": "ps4"}).count()
        r = await ps4conn(address="192.168.1.60", user="1a2b3c4d")
        ok(r.json()["account"]["games"] == 2 and await TrophyProgress.find({"source": "ps4"}).count() == n > 0, "new IP address: same console, nothing lost")
        await ps4conn(address="192.168.1.50", user="1a2b3c4d")
        print("G. jailbroken PS4")

        # ================= E. manual links =================
        o = (await c.get(f"/games/{odd}/trophies/options?system=ps5", headers=A)).json()
        ok([x["name"] for x in o] == ["Other Game"], "options for that platform only")
        ok((await c.get(f"/games/{odd}/trophies/options?system=ps4", headers=A)).status_code == 422, "platform not played")
        put = lambda g, **b: c.put(f"/games/{g}/trophies/link", headers=A, json=b)
        ok((await put(odd, system="ps5", set_id="NPWR1_00")).status_code == 422, "not in the list")
        r = await put(odd, system="ps5", set_id="NPWR2_00"); ok(r.json()[0]["link"]["manual"] and len(r.json()[0]["trophies"]) == 4, r.text[:200])
        r = await put(tlou, system="ps4", set_id=None); await resync()
        ok((await trophies(tlou)).json()[0]["link"] == {"system": "ps4", "set_id": None, "name": "", "manual": True}, "“no trophies” survives a sync")
        ok((await c.get("/games/", headers=A)).json()[0]["trophy_links"] == [], "not part of the list")

        # ================= F. leaving =================
        b = await c.get("/backup/export", headers=A)
        ok(b.status_code == 200 and "connections" not in b.json()["collections"] and "trophy_progress" in b.json()["collections"], "backup has trophies, no logins")
        ok((await c.delete("/connections/steam", headers=A)).json()["account"] is None and (await trophies(sky)).json()[0]["trophies"], "disconnect keeps trophies")
        os.environ["CONNECTIONS_KEY"] = "a different long text"; await resync()
        ok((await conn(A, "psn"))["account"]["needs_login"], "changed key: connect again")
        await usersvc.delete_user_completely(ana)
        ok(not await Connection.find_all().count() and not await TrophyProgress.find_all().count(), "account deleted: connections and progress gone")
        print("E/F. manual links, backup, disconnect, delete")
    print(f"\nALL {ok_count} CHECKS PASSED")

asyncio.run(main_())
