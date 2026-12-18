"""Trophies / achievements, kept here so that looking at a game never waits for Steam, PSN or
RetroAchievements.

  Connection      a user's account on a service, and the games that account has
  TrophySet       one game's list of trophies on one service; shared by all users
  TrophyProgress  what one user earned in a set, per source
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

import pymongo
from beanie import Document, PydanticObjectId
from pydantic import BaseModel, Field
from pymongo import IndexModel

from app.models.catalog import utcnow


class Title(BaseModel):
    """A game as the service knows it."""

    set_id: str  # Steam app id, PSN "NPWR12345_00", RetroAchievements game id
    name: str
    systems: list[str] = []  # keys from core/game_systems.py
    activity: int = 0  # changes when the user played / earned something (unix time)
    extra: str = ""  # whatever the service needs to look it up again


class Connection(Document):
    owner_id: PydanticObjectId
    service: str
    account_id: str
    account_name: str
    secret: Optional[str] = None  # encrypted, see core/secrets.py
    titles: list[Title] = []
    titles_at: Optional[datetime] = None
    error: Optional[str] = None  # shown to the user; None = fine
    needs_login: bool = False  # the service no longer accepts the stored login
    connected_at: datetime = Field(default_factory=utcnow)
    last_attempt_at: Optional[datetime] = None
    last_sync_at: Optional[datetime] = None
    offline_since: Optional[datetime] = None  # a console that hasn't answered since then

    class Settings:
        name = "connections"
        indexes = [IndexModel([("owner_id", pymongo.ASCENDING), ("service", pymongo.ASCENDING)], unique=True)]


class TrophyInfo(BaseModel):
    id: str
    name: str
    description: str = ""
    icon: Optional[str] = None
    group: str = ""  # DLC name; "" = base game
    hidden: bool = False
    grade: Optional[str] = None  # PSN: platinum / gold / silver / bronze
    points: Optional[int] = None  # RetroAchievements
    rarity: Optional[float] = None  # % of players who have it


class TrophySet(Document):
    key: str  # "<service>:<set id>"
    name: str
    trophies: list[TrophyInfo] = []
    fetched_at: datetime = Field(default_factory=utcnow)
    partial: bool = False  # from a source without icons / percentages (a console): replaced by a full one

    class Settings:
        name = "trophy_sets"
        indexes = [IndexModel([("key", pymongo.ASCENDING)], unique=True)]


class Earned(BaseModel):
    id: str
    at: Optional[datetime] = None  # UTC; None = the service doesn't say when
    hardcore: bool = False  # RetroAchievements


class TrophyProgress(Document):
    owner_id: PydanticObjectId
    key: str  # TrophySet.key
    # Where this came from: the service's name. Something else that knows about the same set (an
    # offline console) can add its own row; a trophy earned in any of them counts as earned.
    source: str
    earned: list[Earned] = []
    activity: int = 0  # Title.activity when this was read
    synced_at: datetime = Field(default_factory=utcnow)

    class Settings:
        name = "trophy_progress"
        indexes = [IndexModel([("owner_id", pymongo.ASCENDING), ("key", pymongo.ASCENDING),
                               ("source", pymongo.ASCENDING)], unique=True)]
