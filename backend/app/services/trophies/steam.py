"""Steam, through its official Web API. One key for the whole server (STEAM_API_KEY, free at
https://steamcommunity.com/dev/apikey); users only say which profile is theirs. It reads public data,
so a user's Steam privacy setting "Game details" has to be Public."""
from __future__ import annotations

import os
import re
from typing import Optional

from app.models.trophies import Earned, Title, TrophyInfo
from app.services.trophies.base import Account, Fetched, Service, ServiceError, from_unix, get_json

API = "https://api.steampowered.com"
ICONS = "https://cdn.cloudflare.steamstatic.com/steamcommunity/public/images/apps"
PRIVATE = ("Steam doesn't let us see this profile's games. In Steam: Edit Profile > Privacy Settings, "
           "set “My profile” and “Game details” to Public.")


def _key() -> str:
    return os.getenv("STEAM_API_KEY", "").strip()


class Steam(Service):
    name = "steam"
    label = "Steam"
    needs_secret = False

    def unavailable(self) -> Optional[str]:
        return None if _key() else "The admin has to set STEAM_API_KEY on the server first."

    async def _get(self, path: str, **params) -> tuple[int, dict]:
        status, body = await get_json(self.label, f"{API}/{path}", params={"key": _key(), **params})
        return status, body if isinstance(body, dict) else {}

    async def connect(self, fields):
        text = fields.get("profile", "").strip().rstrip("/")
        m = re.fullmatch(r"(?:(?:https?://)?(?:www\.)?steamcommunity\.com/(?:profiles|id)/)?([\w-]{2,64})", text)
        if not m:
            raise ServiceError("Enter your Steam profile link, for example https://steamcommunity.com/id/yourname")
        steam_id = m[1] if re.fullmatch(r"7656\d{13}", m[1]) else None
        if not steam_id:
            _, body = await self._get("ISteamUser/ResolveVanityURL/v1/", vanityurl=m[1])
            steam_id = body.get("response", {}).get("steamid")
        status, body = await self._get("ISteamUser/GetPlayerSummaries/v2/", steamids=steam_id or "0")
        if status in (401, 403):
            raise ServiceError("Steam rejected the server's STEAM_API_KEY. The admin has to check it.")
        players = body.get("response", {}).get("players") or []
        if not steam_id or not players:
            raise ServiceError("Steam doesn't know that profile. Copy the link from your profile page.")
        return Account(id=steam_id, name=players[0].get("personaname") or steam_id)

    async def titles(self, account):
        _, body = await self._get("IPlayerService/GetOwnedGames/v1/", steamid=account.id,
                                  include_appinfo="true", include_played_free_games="true")
        response = body.get("response", {})
        if "game_count" not in response:  # private profiles answer with an empty object
            raise ServiceError(PRIVATE)
        return [Title(set_id=str(g["appid"]), name=g.get("name") or str(g["appid"]), systems=["steam"],
                      activity=g.get("rtime_last_played") or g.get("playtime_forever") or 0)
                for g in response.get("games", [])]

    async def fetch(self, account, title, known):
        status, body = await get_json(self.label, f"{API}/IPlayerService/GetGameAchievements/v1/",
                                      params={"appid": title.set_id, "language": "english"})
        if status != 200 or not isinstance(body, dict):
            raise ServiceError("Steam didn't return this game's achievements.")
        trophies = [
            TrophyInfo(
                id=a["internal_name"], name=a.get("localized_name") or a["internal_name"],
                description=a.get("localized_desc") or "", hidden=bool(a.get("hidden")),
                icon=f"{ICONS}/{title.set_id}/{a['icon']}" if a.get("icon") else None,
                rarity=float(a["player_percent_unlocked"]) if a.get("player_percent_unlocked") else None,
            )
            for a in body.get("response", {}).get("achievements") or [] if not a.get("archived")
        ]
        earned: list[Earned] = []
        if trophies:
            # Only for a game this account has: for any other Steam answers 403 "Profile is not public",
            # even for a public profile. Whether the profile is public is checked by titles() already.
            _, body = await self._get("ISteamUserStats/GetPlayerAchievements/v1/", steamid=account.id, appid=title.set_id)
            earned = [Earned(id=a["apiname"], at=from_unix(a.get("unlocktime")))
                      for a in body.get("playerstats", {}).get("achievements") or [] if a.get("achieved")]
        return Fetched(title.name, trophies, earned)
