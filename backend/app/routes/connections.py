"""Settings > Connected accounts: a user's Steam / PSN / RetroAchievements accounts."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException

from app.core.auth import current_user
from app.core.listing import _raw_collection
from app.core.secrets import can_encrypt, encrypt
from app.models.catalog import utcnow
from app.models.trophies import Connection, TrophyProgress
from app.models.user import User
from app.services.trophies.base import Service, ServiceError, Unreachable
from app.services.trophies.sync import SERVICES, running, start_sync

router = APIRouter(prefix="/connections", tags=["connections"])


def _service(name: str) -> Service:
    if name not in SERVICES:
        raise HTTPException(404, "Unknown service")
    return SERVICES[name]


def _unavailable(service: Service) -> Optional[str]:
    if service.needs_secret and not can_encrypt():
        return "The admin has to set CONNECTIONS_KEY on the server first."
    return service.unavailable()


def _public(service: Service, conn: Optional[Connection]) -> dict:
    """Never includes the stored login."""
    return {
        "service": service.name,
        "label": service.label,
        "unavailable": _unavailable(service),
        "account": {
            "name": conn.account_name,
            "games": len(conn.titles),
            "error": conn.error,
            "needs_login": conn.needs_login,
            "last_sync_at": conn.last_sync_at.isoformat() + "Z" if conn.last_sync_at else None,
            "offline_since": conn.offline_since.isoformat() + "Z" if conn.offline_since else None,
            "syncing": running.get(str(conn.id)),  # null = not now, "" = starting, "3 of 40"
        } if conn else None,
    }


async def _mine(user: User, service: str) -> Optional[Connection]:
    return await Connection.find_one({"owner_id": user.id, "service": service})


@router.get("/")
async def list_connections(user: User = Depends(current_user)):
    return [_public(s, await _mine(user, s.name)) for s in SERVICES.values()]


@router.post("/{name}")
async def connect(name: str, fields: dict[str, str], user: User = Depends(current_user)):
    """Connect an account, or replace / renew the one that is connected."""
    service = _service(name)
    if reason := _unavailable(service):
        raise HTTPException(503, reason)
    if any(len(v) > 2000 for v in fields.values()):
        raise HTTPException(422, "That's too long.")
    offline = None
    try:
        account = await service.connect(fields)
        try:
            titles = await service.titles(account)  # also proves that the account can be read
        except Unreachable:
            if not service.sometimes_offline:
                raise
            titles, offline = [], utcnow()  # a console that is off now: read when it's on
    except ServiceError as e:
        raise HTTPException(400, str(e))

    old = await _mine(user, name)
    if old and not service.same_account(old.account_id, account.id):  # somebody else's trophies now
        await _raw_collection(TrophyProgress).delete_many({"owner_id": user.id, "source": name})
    if offline and old and service.same_account(old.account_id, account.id):
        titles = old.titles  # what it knew stays until the console answers again
    conn = Connection(owner_id=user.id, service=name, account_id=account.id, account_name=account.name,
                      secret=encrypt(account.secret) if service.needs_secret else None, titles=titles,
                      titles_at=None if offline else utcnow(), offline_since=offline)
    if old:
        await old.delete()  # a new id: a sync still running for the old one stops by itself
    await conn.insert()
    if not offline:
        start_sync(conn)
    return _public(service, conn)


@router.post("/{name}/sync")
async def sync_now(name: str, user: User = Depends(current_user)):
    conn = await _mine(user, _service(name).name)
    if not conn:
        raise HTTPException(404, "That account isn't connected.")
    start_sync(conn)
    return {"ok": True}


@router.delete("/{name}")
async def disconnect(name: str, user: User = Depends(current_user)):
    """Forget the login. Trophies that were already saved stay."""
    service = _service(name)
    conn = await _mine(user, name)
    if conn:
        await conn.delete()
    return _public(service, None)
