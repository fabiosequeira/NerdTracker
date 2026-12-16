"""Login / logout and "my account" (profile, library tabs, password, profile picture)."""
from __future__ import annotations

from typing import Optional, get_args

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict

from app.core.auth import (
    _DUMMY_HASH, bearer_token, check_not_locked, check_password_rules, create_session, current_user,
    end_session, end_sessions_of, hash_password, record_failure, record_success, verify_password,
)
from app.models.catalog import utcnow
from app.models.user import LibraryTab, User
from app.routes.users import remove_avatar, store_avatar
from app.services.users import public_user

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str
    password: str


@router.post("/login")
async def login(body: LoginBody):
    username = (body.username or "").strip().lower()[:64]
    check_not_locked(username)
    user = await User.find_one(User.username == username) if username else None
    ok = await verify_password(body.password[:200], user.password_hash if user else _DUMMY_HASH)
    if not user or not ok:
        record_failure(username)
        raise HTTPException(401, "Wrong username or password.")
    record_success(username)
    return {"token": await create_session(user), "user": public_user(user)}


@router.post("/logout")
async def logout(request: Request, _: User = Depends(current_user)):
    token = bearer_token(request)
    if token:
        await end_session(token)
    return {"ok": True}


@router.get("/me")
async def me(user: User = Depends(current_user)):
    return public_user(user)


class ProfileUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    display_name: Optional[str] = None
    hidden_tabs: Optional[list[LibraryTab]] = None  # the complete list; [] = show every tab


@router.patch("/me")
async def update_me(body: ProfileUpdate, user: User = Depends(current_user)):
    changes: dict = {}
    if body.display_name is not None:
        name = body.display_name.strip()[:60]
        if not name:
            raise HTTPException(422, "Display name can't be empty.")
        changes["display_name"] = name
    if body.hidden_tabs is not None:
        all_tabs = get_args(LibraryTab)
        hidden = [t for t in all_tabs if t in body.hidden_tabs]  # no duplicates, fixed order
        if len(hidden) == len(all_tabs):
            raise HTTPException(422, "Keep at least one tab on.")
        changes["hidden_tabs"] = hidden
    if changes:
        await user.set(changes)
    return public_user(user)


class PasswordChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    current_password: str
    new_password: str


@router.post("/me/password")
async def change_password(body: PasswordChange, request: Request, user: User = Depends(current_user)):
    if not await verify_password(body.current_password[:200], user.password_hash):
        raise HTTPException(403, "Your current password is wrong.")
    check_password_rules(body.new_password)
    await user.set({"password_hash": await hash_password(body.new_password), "password_changed_at": utcnow()})
    await end_sessions_of(user.id, except_token=bearer_token(request))  # log out other devices
    return {"ok": True}


@router.put("/me/avatar")
async def upload_avatar(request: Request, user: User = Depends(current_user)):
    """Body: the image file itself (JPEG / PNG / WebP / GIF, max 2 MB)."""
    await store_avatar(user, await _read_limited(request))
    return public_user(user)


@router.delete("/me/avatar")
async def delete_avatar(user: User = Depends(current_user)):
    await remove_avatar(user)
    return public_user(user)


async def _read_limited(request: Request, limit: int = 2 * 1024 * 1024) -> bytes:
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > limit:
        raise HTTPException(413, "The picture is larger than 2 MB.")
    chunks, size = [], 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > limit:
            raise HTTPException(413, "The picture is larger than 2 MB.")
        chunks.append(chunk)
    return b"".join(chunks)
