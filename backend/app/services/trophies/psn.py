"""PlayStation Network. Sony has no public API: this uses the one behind the PlayStation mobile app, the
same way the psn-api library does. The user pastes their NPSSO code once; it is exchanged for a login that
lasts about two months, after which they paste a new one. The NPSSO itself is never stored."""
from __future__ import annotations

import asyncio
import json
import re
import time
from typing import Optional
from urllib.parse import parse_qs, urlsplit

import httpx

from app.models.trophies import Earned, Title, TrophyInfo
from app.services.trophies.base import (
    Account, Fetched, LoginExpired, Service, ServiceError, get_json, parse_time, unix,
)

AUTH = "https://ca.account.sony.com/api/authz/v3/oauth"
TROPHIES = "https://m.np.playstation.com/api/trophy/v1"
PROFILE = "https://us-prof.np.community.playstation.net/userProfile/v1/users/me/profile2"
# the same values for everybody, from the psn-api library
CLIENT_ID = "09515159-7237-4370-9b40-3806e67c0891"
CLIENT_AUTH = "Basic MDk1MTUxNTktNzIzNy00MzcwLTliNDAtMzgwNmU2N2MwODkxOnVjUGprYTV0bnRCMktxc1A="
REDIRECT = "com.scee.psxandroid.scecompcall://redirect"
SCOPE = "psn:mobile.v2.core psn:clientapp"
SYSTEM_OF = {"PS5": "ps5", "PS4": "ps4", "PS3": "ps3", "PSVITA": "psvita"}
EXPIRED = "PlayStation signed us out. Connect the account again with a new NPSSO code."


async def _auth(method: str, path: str, **kwargs) -> httpx.Response:
    # A client of its own every time: Sony answers with session cookies, and the app's shared client
    # would send one user's cookies along with the next user's login.
    try:
        async with httpx.AsyncClient(timeout=25, follow_redirects=False) as client:
            resp = await client.request(method, f"{AUTH}/{path}", **kwargs)
    except httpx.HTTPError:
        raise ServiceError("Couldn't reach PlayStation Network. It will be tried again later.") from None
    if resp.status_code == 429 or resp.status_code >= 500:
        raise ServiceError("PlayStation Network is busy right now. It will be tried again later.")
    return resp


async def _tokens(**form) -> dict:
    resp = await _auth("POST", "token", data={**form, "token_format": "jwt"}, headers={"Authorization": CLIENT_AUTH})
    if resp.status_code != 200:
        raise LoginExpired(EXPIRED)
    body = resp.json()
    return {"access": body["access_token"], "access_until": int(time.time()) + body.get("expires_in", 3600) - 120,
            "refresh": body.get("refresh_token") or form.get("refresh_token")}


class PSN(Service):
    name = "psn"
    label = "PlayStation Network"
    pause = 8.0  # about 300 requests per 15 minutes are tolerated; a game takes 1 to 4

    async def _access(self, account: Account) -> str:
        if account.secret.get("access_until", 0) < time.time():
            if not account.secret.get("refresh"):
                raise LoginExpired(EXPIRED)
            account.secret = await _tokens(grant_type="refresh_token", refresh_token=account.secret["refresh"], scope=SCOPE)
            if account.save_secret:
                await account.save_secret(account.secret)
        return account.secret["access"]

    async def _get(self, account: Account, url: str, **params) -> tuple[int, dict]:
        headers = {"Authorization": f"Bearer {await self._access(account)}", "Accept-Language": "en-US"}
        status, body = await get_json(self.label, url, params=params, headers=headers)
        if status == 401:
            raise LoginExpired(EXPIRED)
        return status, body if isinstance(body, dict) else {}

    async def _pages(self, account: Account, url: str, key: str, missing: tuple[int, ...] = (404,),
                     **params) -> Optional[list[dict]]:
        """All rows, or None if it doesn't exist (one of the `missing` statuses)."""
        rows: list[dict] = []
        offset = 0
        while True:
            status, body = await self._get(account, url, offset=offset, **params)
            if status in missing:
                return None
            if status != 200:
                raise ServiceError("PlayStation Network refused to show these trophies.")
            rows += body.get(key) or []
            following = body.get("nextOffset")
            if not following or following <= offset:
                return rows
            offset = following

    async def connect(self, fields):
        text = fields.get("npsso", "").strip()
        if text.startswith("{"):  # the whole page was pasted
            try:
                text = str(json.loads(text).get("npsso", ""))
            except ValueError:
                text = ""
        if not re.fullmatch(r"[A-Za-z0-9]{40,100}", text):
            raise ServiceError("That isn't an NPSSO code. It's the 64 letters and digits between the quotes.")
        resp = await _auth("GET", "authorize", headers={"Cookie": f"npsso={text}"}, params={
            "access_type": "offline", "client_id": CLIENT_ID, "redirect_uri": REDIRECT, "response_type": "code", "scope": SCOPE})
        location = resp.headers.get("location", "")
        code = parse_qs(urlsplit(location).query).get("code")
        if not location.startswith(REDIRECT) or not code:
            raise ServiceError("PlayStation didn't accept that code. Sign in at playstation.com and get a new one.")
        account = Account(id="", name="", secret=await _tokens(
            grant_type="authorization_code", code=code[0], redirect_uri=REDIRECT))
        _, body = await self._get(account, PROFILE, fields="onlineId,accountId")
        profile = body.get("profile") or {}
        if not profile.get("accountId"):
            raise ServiceError("PlayStation accepted the code but didn't say whose account it is. Try again.")
        account.id, account.name = str(profile["accountId"]), profile.get("onlineId") or "PSN account"
        return account

    async def titles(self, account):
        rows = await self._pages(account, f"{TROPHIES}/users/me/trophyTitles", "trophyTitles", limit=800) or []
        return [Title(set_id=r["npCommunicationId"], name=r["trophyTitleName"],
                      systems=[SYSTEM_OF[p] for p in r.get("trophyTitlePlatform", "").replace(" ", "").split(",") if p in SYSTEM_OF],
                      activity=unix(parse_time(r.get("lastUpdatedDateTime"))), extra=r.get("npServiceName", ""))
                for r in rows]

    async def fetch(self, account, title, known):
        service = title.extra or ("trophy2" if title.systems == ["ps5"] else "trophy")
        path = f"npCommunicationIds/{title.set_id}/trophyGroups"
        # not played on this account (e.g. only on a jailbroken console): nothing earned, the list still loads
        mine = await self._pages(account, f"{TROPHIES}/users/me/{path}/all/trophies", "trophies",
                                 missing=(403, 404), npServiceName=service) or []
        earned = [Earned(id=str(t["trophyId"]), at=parse_time(t.get("earnedDateTime"))) for t in mine if t.get("earned")]
        rarity = {str(t["trophyId"]): float(t["trophyEarnedRate"]) for t in mine if t.get("trophyEarnedRate")}
        if known:
            return Fetched(title.name, None, earned, rarity)

        rows = await self._pages(account, f"{TROPHIES}/{path}/all/trophies", "trophies", npServiceName=service)
        if rows is None:
            raise ServiceError("PlayStation Network doesn't have this trophy list.")
        _, groups = await self._get(account, f"{TROPHIES}/{path}", npServiceName=service)
        names = {g["trophyGroupId"]: g.get("trophyGroupName") or "DLC" for g in groups.get("trophyGroups") or []}
        trophies = [
            TrophyInfo(id=str(t["trophyId"]), name=t.get("trophyName") or "Hidden trophy", description=t.get("trophyDetail") or "",
                       icon=t.get("trophyIconUrl"), hidden=bool(t.get("trophyHidden")), grade=t.get("trophyType"),
                       group="" if t.get("trophyGroupId", "default") == "default" else names.get(t["trophyGroupId"], "DLC"),
                       rarity=rarity.get(str(t["trophyId"])))
            for t in rows
        ]
        return Fetched(title.name, trophies, earned)
