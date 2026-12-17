"""Epic Games is no longer a platform: games played there count as Steam (PC) games.

Runs on every start and finds nothing once done; it also catches an old backup restored later.
"""
from app.core.listing import _raw_collection
from app.models.game import Game


async def epic_to_steam() -> int:
    games = _raw_collection(Game)
    changed = 0
    async for doc in games.find({"played_on": "epic"}, {"played_on": 1, "trophy_links": 1}):
        played_on = list(dict.fromkeys("steam" if s == "epic" else s for s in doc["played_on"]))
        links = [x for x in doc.get("trophy_links") or [] if x.get("system") != "epic"]
        await games.update_one({"_id": doc["_id"]}, {"$set": {"played_on": played_on, "trophy_links": links}})
        changed += 1
    if changed:
        print(f"🎮 moved {changed} game(s) from Epic Games to Steam")
    return changed
