"""Account bootstrap, migration of the pre-users library, and account deletion."""
from __future__ import annotations

import os
import re

from beanie import PydanticObjectId
from fastapi import HTTPException

from app.core.auth import check_password_rules, hash_password
from app.core.listing import _raw_collection
from app.core.ownership import LIBRARY_MODELS
from app.models.catalog import CatalogKey
from app.models.trophies import Connection, TrophyProgress
from app.models.user import Session, User

USERNAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{1,30}[a-z0-9]$")
# claim keys are "<owner id>:<kind>:<key>"; anything else is from before users existed
OWNED_KEY_RE = re.compile(r"^[0-9a-f]{24}:")


def normalize_username(raw: str) -> str:
    name = (raw or "").strip().lower()
    if not USERNAME_RE.match(name):
        raise HTTPException(422, "Username: 3-32 characters, letters, numbers, dot, dash or underscore, "
                                 "starting and ending with a letter or number.")
    return name


def public_user(user: User, *, admin_view: bool = False) -> dict:
    """What the API ever says about a user. Never includes the password hash."""
    out = {
        "id": str(user.id),
        "username": user.username,
        "display_name": user.display_name,
        "is_admin": user.is_admin,
        "is_owner": user.is_owner,
        "avatar_url": f"/users/{user.id}/avatar?v={user.avatar_version}" if user.avatar_version else None,
        "hidden_tabs": user.hidden_tabs,
    }
    if admin_view:
        out["created_at"] = user.created_at.isoformat() + "Z"
    return out


async def create_user(username: str, password: str, display_name: str | None = None, *,
                      is_admin: bool = False, is_owner: bool = False) -> User:
    username = normalize_username(username)
    check_password_rules(password)
    display = (display_name or "").strip()[:60] or username
    if await User.find_one(User.username == username):
        raise HTTPException(409, f"The username “{username}” is taken.")
    user = User(username=username, display_name=display, password_hash=await hash_password(password),
                is_admin=is_admin or is_owner, is_owner=is_owner)
    await user.insert()
    return user


async def library_owner() -> User | None:
    """Who unowned (pre-users / restored-from-old-backup) data belongs to: the owner admin."""
    return await User.find_one(User.is_owner == True) or await User.find_one(User.is_admin == True)  # noqa: E712


async def ensure_owner_account() -> User:
    """First start with users: create the owner admin from .env. Later starts: no-op."""
    owner = await library_owner()
    if owner:
        return owner
    if await User.find_one({}):
        raise RuntimeError("Users exist but none is an admin. Run: python -m app.utils.set_password <username> --admin")
    username = os.getenv("ADMIN_USERNAME", "fabioadmin")
    password = os.getenv("ADMIN_PASSWORD")
    if not password:
        raise RuntimeError(
            "No users yet. Set ADMIN_PASSWORD (and optionally ADMIN_USERNAME) in .env and restart: "
            "that creates your admin account and moves the existing library into it."
        )
    owner = await create_user(username, password, username, is_admin=True, is_owner=True)
    print(f"👤 Created owner admin account '{owner.username}'.")
    return owner


async def adopt_unowned_data(owner_id: PydanticObjectId) -> dict[str, int]:
    """Give every item without an owner to `owner_id`, and scope old claim keys to them.

    Runs on every start (finds nothing after the first time) and after a full-database restore
    from a backup made before users existed. Never touches items that already have an owner.
    """
    moved: dict[str, int] = {}
    for name, model in LIBRARY_MODELS.items():
        res = await _raw_collection(model).update_many(
            {"$or": [{"owner_id": {"$exists": False}}, {"owner_id": None}]}, {"$set": {"owner_id": owner_id}}
        )
        if res.modified_count:
            moved[name] = res.modified_count

    keys = _raw_collection(CatalogKey)
    legacy = await keys.find({"key": {"$not": OWNED_KEY_RE}}, {"_id": 1, "key": 1, "doc_id": 1}).to_list(length=None)
    for row in legacy:
        new_key = f"{owner_id}:{row['key']}"
        if await keys.find_one({"key": new_key}):
            await keys.delete_one({"_id": row["_id"]})  # already converted (e.g. interrupted earlier run)
        else:
            await keys.update_one({"_id": row["_id"]}, {"$set": {"key": new_key}})
    if legacy:
        moved["catalog_keys"] = len(legacy)
    if moved:
        print(f"👤 Moved existing data into the owner's library: {moved}")
    return moved


async def delete_library(owner_id: PydanticObjectId) -> dict[str, int]:
    removed = {}
    for name, model in LIBRARY_MODELS.items():
        res = await _raw_collection(model).delete_many({"owner_id": owner_id})
        removed[name] = res.deleted_count
    await _raw_collection(CatalogKey).delete_many({"key": {"$regex": f"^{owner_id}:"}})
    return removed


async def delete_user_completely(user: User) -> dict[str, int]:
    removed = await delete_library(user.id)
    await Session.find(Session.user_id == user.id).delete()
    await _raw_collection(Connection).delete_many({"owner_id": user.id})
    await _raw_collection(TrophyProgress).delete_many({"owner_id": user.id})
    from app.routes.users import AVATARS  # local import: avoids a cycle

    await AVATARS().delete_one({"_id": user.id})
    await user.delete()
    return removed
