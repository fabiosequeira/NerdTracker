"""RetroAchievements, through its official Web API. Every user has their own key, on their RA settings page."""
from __future__ import annotations

from app.core.cache import TTLCache
from app.core.game_systems import SYSTEMS
from app.models.trophies import Earned, Title, TrophyInfo
from app.services.trophies.base import (
    Account, Fetched, LoginExpired, Service, ServiceError, get_json, parse_time, unix,
)

API = "https://retroachievements.org/API"
MEDIA = "https://media.retroachievements.org"
SYSTEM_OF = {s.ra_console_id: s.key for s in SYSTEMS if s.ra_console_id}
CONSOLE_OF = {v: k for k, v in SYSTEM_OF.items()}
UNEXPECTED = "RetroAchievements gave an unexpected answer. It will be tried again later."

# RA asks for this list to be cached; it is the same for everybody
_game_lists = TTLCache(ttl=24 * 3600, maxsize=80)


class RetroAchievements(Service):
    name = "retroachievements"
    label = "RetroAchievements"

    async def _get(self, account: Account, endpoint: str, **params):
        status, body = await get_json(self.label, f"{API}/API_{endpoint}.php",
                                      params={"y": account.secret.get("key", ""), **params})
        if status in (401, 403):
            raise LoginExpired("RetroAchievements doesn't accept this web API key.")
        if status == 404:
            return None
        if status != 200:
            raise ServiceError(UNEXPECTED)
        return body

    async def connect(self, fields):
        username, key = fields.get("username", "").strip(), fields.get("key", "").strip()
        if not username or not key:
            raise ServiceError("Enter both your username and your web API key.")
        account = Account(id=username, name=username, secret={"key": key})
        profile = await self._get(account, "GetUserProfile", u=username)
        if not isinstance(profile, dict) or not profile.get("User"):
            raise ServiceError("RetroAchievements has no user with that name.")
        account.id = profile.get("ULID") or profile["User"]  # names can change, this can't
        account.name = profile["User"]
        return account

    async def titles(self, account):
        rows: list[dict] = []
        while True:
            page = await self._get(account, "GetUserCompletionProgress", u=account.id, c=500, o=len(rows)) or {}
            batch = page.get("Results") or []
            rows += batch
            if not batch or len(rows) >= page.get("Total", 0):
                break
        return [Title(set_id=str(r["GameID"]), name=r["Title"], systems=[SYSTEM_OF[r["ConsoleID"]]],
                      activity=unix(parse_time(r.get("MostRecentAwardedDate"))))
                for r in rows if r.get("ConsoleID") in SYSTEM_OF]

    async def options(self, account, system, titles):
        """Every game of that console that has achievements, played or not."""
        async def load():
            games = await self._get(account, "GetGameList", i=CONSOLE_OF[system], f=1)
            if not isinstance(games, list):
                raise ServiceError(UNEXPECTED)
            return games

        activity = {t.set_id: t.activity for t in titles}
        return [Title(set_id=str(g["ID"]), name=g["Title"], systems=[system], activity=activity.get(str(g["ID"]), 0))
                for g in await _game_lists.get_or_load(system, load)]

    async def fetch(self, account, title, known):
        game = await self._get(account, "GetGameInfoAndUserProgress", u=account.id, g=title.set_id)
        if not isinstance(game, dict) or not game.get("ID"):
            raise ServiceError("RetroAchievements doesn't have this game any more.")
        rows = game.get("Achievements") or {}
        rows = sorted(rows.values() if isinstance(rows, dict) else rows, key=lambda a: (a.get("DisplayOrder") or 0, a["ID"]))
        players = game.get("NumDistinctPlayers") or game.get("NumDistinctPlayersCasual") or 0
        trophies = [
            TrophyInfo(id=str(a["ID"]), name=a["Title"], description=a.get("Description") or "",
                       icon=f"{MEDIA}/Badge/{a['BadgeName']}.png" if a.get("BadgeName") else None, points=a.get("Points"),
                       rarity=min(100.0, round(100 * (a.get("NumAwarded") or 0) / players, 1)) if players else None)
            for a in rows
        ]
        earned = [Earned(id=str(a["ID"]), at=parse_time(a.get("DateEarned") or a.get("DateEarnedHardcore")),
                         hardcore=bool(a.get("DateEarnedHardcore")))
                  for a in rows if a.get("DateEarned") or a.get("DateEarnedHardcore")]
        return Fetched(game.get("Title") or title.name, trophies, earned)
