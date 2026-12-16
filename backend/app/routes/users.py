"""User management (admins) and profile pictures.

Admin rules:
  * any admin can create users, reset their passwords, make them admin or not, and delete them;
  * nobody can delete their own account or change their own admin status here (no locking yourself out);
  * the owner account (the one created from .env) can't be deleted or demoted by anyone.
"""
from __future__ import annotations

import io
from typing import Optional

from beanie import PydanticObjectId
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict

from app.core.auth import admin_user, check_password_rules, end_sessions_of, hash_password
from app.core.listing import _raw_collection
from app.core.ownership import LIBRARY_MODELS
from app.models.catalog import utcnow
from app.models.user import User

router = APIRouter(prefix="/users", tags=["users"])
public_router = APIRouter(prefix="/users", tags=["users"])  # the avatar image (no login: <img> tags can't send one)

AVATAR_SIZE = 256
AVATAR_MAX_BYTES = 2 * 1024 * 1024


def AVATARS():
    return _raw_collection(User).database["avatars"]


# --- profile pictures ---------------------------------------------------------------------------
def _process_avatar(raw: bytes) -> bytes:
    """Any normal photo in, a 256x256 WebP out: rotated as the camera meant it, centre-cropped to a
    square (the UI shows it as a circle), metadata such as GPS location stripped."""
    from PIL import Image, ImageOps, UnidentifiedImageError

    Image.MAX_IMAGE_PIXELS = 50_000_000  # refuse decompression bombs
    try:
        img = Image.open(io.BytesIO(raw))
        if img.format not in ("JPEG", "PNG", "WEBP", "GIF", "MPO"):
            raise HTTPException(415, "Use a JPEG, PNG, WebP or GIF picture.")
        img.seek(0)  # first frame of animations
        img = ImageOps.exif_transpose(img)
        img = img.convert("RGBA") if img.mode in ("RGBA", "LA", "P") else img.convert("RGB")
        img = ImageOps.fit(img, (AVATAR_SIZE, AVATAR_SIZE), method=Image.LANCZOS, centering=(0.5, 0.4))
        if img.mode == "RGBA":  # transparent PNGs: flatten onto the app's dark background
            bg = Image.new("RGB", img.size, (31, 41, 55))
            bg.paste(img, mask=img.split()[3])
            img = bg
        out = io.BytesIO()
        img.save(out, "WEBP", quality=85, method=4)
        return out.getvalue()
    except HTTPException:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError, SyntaxError):
        raise HTTPException(415, "That file isn't a picture we can read. Use a JPEG, PNG, WebP or GIF.")


async def store_avatar(user: User, raw: bytes) -> None:
    if not raw:
        raise HTTPException(422, "No picture received.")
    if len(raw) > AVATAR_MAX_BYTES:
        raise HTTPException(413, "The picture is larger than 2 MB.")
    import asyncio

    data = await asyncio.to_thread(_process_avatar, raw)
    version = (user.avatar_version or 0) + 1
    await AVATARS().replace_one(
        {"_id": user.id}, {"_id": user.id, "data": data, "content_type": "image/webp", "updated_at": utcnow()}, upsert=True
    )
    await user.set({"avatar_version": version})


async def remove_avatar(user: User) -> None:
    await AVATARS().delete_one({"_id": user.id})
    await user.set({"avatar_version": None})


@public_router.get("/{user_id}/avatar")
async def get_avatar(user_id: PydanticObjectId):
    row = await AVATARS().find_one({"_id": user_id})
    if not row:
        raise HTTPException(404, "No picture")
    # the URL carries ?v=<version>, so a new upload is a new URL: cache the old one forever
    return Response(bytes(row["data"]), media_type=row.get("content_type", "image/webp"),
                    headers={"Cache-Control": "public, max-age=31536000, immutable"})


# --- admin: user management ---------------------------------------------------------------------
async def _target(user_id: PydanticObjectId) -> User:
    user = await User.get(user_id)
    if not user:
        raise HTTPException(404, "User not found")
    return user


async def _item_counts(user_id: PydanticObjectId) -> int:
    total = 0
    for model in LIBRARY_MODELS.values():
        total += await _raw_collection(model).count_documents({"owner_id": user_id})
    return total


@router.get("/")
async def list_users(_: User = Depends(admin_user)):
    from app.services.users import public_user

    users = await User.find_all().sort("created_at").to_list()
    return [{**public_user(u, admin_view=True), "items": await _item_counts(u.id)} for u in users]


class NewUser(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str
    password: str
    display_name: Optional[str] = None
    is_admin: bool = False


@router.post("/", status_code=201)
async def create(body: NewUser, _: User = Depends(admin_user)):
    from app.services.users import create_user, public_user

    user = await create_user(body.username, body.password, body.display_name, is_admin=body.is_admin)
    return {**public_user(user, admin_view=True), "items": 0}


class UserUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    is_admin: Optional[bool] = None
    display_name: Optional[str] = None


@router.patch("/{user_id}")
async def update(user_id: PydanticObjectId, body: UserUpdate, me: User = Depends(admin_user)):
    from app.services.users import public_user

    user = await _target(user_id)
    changes: dict = {}
    if body.is_admin is not None and body.is_admin != user.is_admin:
        if user.id == me.id:
            raise HTTPException(403, "You can't change your own admin status.")
        if user.is_owner:
            raise HTTPException(403, "The owner account always stays an admin.")
        changes["is_admin"] = body.is_admin
    if body.display_name is not None:
        name = body.display_name.strip()[:60]
        if not name:
            raise HTTPException(422, "Display name can't be empty.")
        changes["display_name"] = name
    if changes:
        await user.set(changes)
    return {**public_user(user, admin_view=True), "items": await _item_counts(user.id)}


class PasswordReset(BaseModel):
    model_config = ConfigDict(extra="forbid")
    password: str


@router.post("/{user_id}/password")
async def reset_password(user_id: PydanticObjectId, body: PasswordReset, me: User = Depends(admin_user)):
    user = await _target(user_id)
    if user.is_owner and not me.is_owner:
        raise HTTPException(403, "Only the owner can change the owner's password.")
    check_password_rules(body.password)
    await user.set({"password_hash": await hash_password(body.password), "password_changed_at": utcnow()})
    await end_sessions_of(user.id)  # they log in again with the new password
    return {"ok": True}


@router.delete("/{user_id}")
async def delete(user_id: PydanticObjectId, me: User = Depends(admin_user)):
    from app.services.users import delete_user_completely

    user = await _target(user_id)
    if user.id == me.id:
        raise HTTPException(403, "You can't delete your own account.")
    if user.is_owner:
        raise HTTPException(403, "The owner account can't be deleted.")
    removed = await delete_user_completely(user)
    return {"ok": True, "removed": removed}
